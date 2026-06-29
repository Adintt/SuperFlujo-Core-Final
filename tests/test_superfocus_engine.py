import pytest
from uuid import uuid4, UUID
from sqlalchemy import select

from superflujo_core import (
    create_user,
    create_block,
    create_task,
    change_task_status,
    get_block_by_id,
    mark_block_as_completed,
)
from superflujo_core.superfocus_engine import SuperFocusEngine
from db import SessionLocal
from db.models import Task


# ============================================================
# Helpers
# ============================================================


async def _create_user_and_engine(prefix: str):
    suffix = uuid4().hex[:8]
    user = await create_user(
        f"{prefix}_{suffix}",
        f"{prefix}_{suffix}@example.com",
        "password123",
    )
    return user, SuperFocusEngine(user.id)


# ============================================================
# 6.1 Priorización de tareas
# ============================================================


@pytest.mark.asyncio
async def test_tc_sf_prio_01_non_negotiable_prioritized_over_optional():
    user, engine = await _create_user_and_engine("sf_prio_01")
    block = await create_block(user.id, "PRIO block")

    await create_task(block.id, "Optional", "optional", 0)
    nn_task = await create_task(block.id, "NN", "non_negotiable", 0)

    nxt = await engine.get_next_task()

    assert nxt is not None
    assert nxt["id"] == str(nn_task.id)
    assert nxt["column_type"] == "non_negotiable"


@pytest.mark.asyncio
async def test_tc_sf_prio_02_optional_when_no_non_negotiables():
    user, engine = await _create_user_and_engine("sf_prio_02")
    block = await create_block(user.id, "PRIO block 2")

    await create_task(block.id, "Optional A", "optional", 0)
    nxt = await engine.get_next_task()

    assert nxt is not None
    assert nxt["column_type"] == "optional"


@pytest.mark.asyncio
async def test_tc_sf_prio_03_no_active_tasks_returns_none():
    user, engine = await _create_user_and_engine("sf_prio_03")
    block = await create_block(user.id, "PRIO block 3")
    task = await create_task(block.id, "Done", "optional", 0)
    await change_task_status(task.id, "completed")

    nxt = await engine.get_next_task()

    assert nxt is None


# ============================================================
# 6.2 Rotación circular de bloques
# ============================================================


@pytest.mark.asyncio
async def test_tc_sf_rot_01_alternates_blocks_when_first_exhausted():
    user, engine = await _create_user_and_engine("sf_rot_01")
    block_a = await create_block(user.id, "A")
    block_b = await create_block(user.id, "B")

    task_a = await create_task(block_a.id, "A1", "optional", 0)
    task_b = await create_task(block_b.id, "B1", "optional", 0)

    first = await engine.get_next_task()
    await engine.complete_task(UUID(first["id"]))
    second = await engine.get_next_task()

    assert first is not None
    assert second is not None
    assert first["id"] == str(task_a.id)
    assert second["id"] == str(task_b.id)


@pytest.mark.asyncio
async def test_tc_sf_rot_02_completed_block_is_skipped():
    user, engine = await _create_user_and_engine("sf_rot_02")
    block_a = await create_block(user.id, "A (completed)")
    block_b = await create_block(user.id, "B (active)")

    await create_task(block_a.id, "A1", "optional", 0)
    task_b = await create_task(block_b.id, "B1", "optional", 0)

    await mark_block_as_completed(block_a.id)

    nxt = await engine.get_next_task()

    assert nxt is not None
    assert nxt["block_id"] == str(block_b.id)
    assert nxt["id"] == str(task_b.id)


@pytest.mark.asyncio
async def test_tc_sf_rot_03_single_block_iterates_by_position_order():
    user, engine = await _create_user_and_engine("sf_rot_03")
    block = await create_block(user.id, "Single")

    t0 = await create_task(block.id, "NN0", "non_negotiable", 0)
    t1 = await create_task(block.id, "NN1", "non_negotiable", 1)
    t2 = await create_task(block.id, "NN2", "non_negotiable", 2)

    first = await engine.get_next_task()
    await engine.complete_task(UUID(first["id"]))
    second = await engine.get_next_task()
    await engine.complete_task(UUID(second["id"]))
    third = await engine.get_next_task()

    assert first["id"] == str(t0.id)
    assert second["id"] == str(t1.id)
    assert third["id"] == str(t2.id)


# ============================================================
# 6.3 Control de tareas presentadas
# ============================================================


@pytest.mark.asyncio
async def test_tc_sf_pres_01_refresh_keeps_same_presented_task_until_action():
    user, engine = await _create_user_and_engine("sf_pres_01")
    block = await create_block(user.id, "PRES")

    task = await create_task(block.id, "Task 0", "optional", 0)
    await create_task(block.id, "Task 1", "optional", 1)

    first = await engine.get_next_task()
    second = await engine.get_next_task()

    assert first is not None and second is not None
    assert first["id"] == str(task.id)
    assert second["id"] == str(task.id)


@pytest.mark.asyncio
async def test_tc_sf_pres_02_presented_resets_on_new_iteration():
    user, engine = await _create_user_and_engine("sf_pres_02")
    block = await create_block(user.id, "PRES reset")

    task = await create_task(block.id, "Only task", "optional", 0)

    first = await engine.get_next_task()
    await engine.mark_task_worked()
    second = await engine.get_next_task()

    assert first is not None
    assert second is not None
    assert first["id"] == str(task.id)
    assert second["id"] == str(task.id)


# ============================================================
# 6.4 Acciones del flujo
# ============================================================


@pytest.mark.asyncio
async def test_tc_sf_action_01_ignore_marks_task_for_review_unit():
    _, engine = await _create_user_and_engine("sf_action_01")
    task_id = uuid4()

    await engine.ignore_task(task_id)

    assert task_id in engine.pending_review_tasks


@pytest.mark.asyncio
async def test_tc_sf_action_02_discard_changes_status_and_engine_advances():
    user, engine = await _create_user_and_engine("sf_action_02")
    block = await create_block(user.id, "Action discard")

    t0 = await create_task(block.id, "Task 0", "optional", 0)
    t1 = await create_task(block.id, "Task 1", "optional", 1)

    first = await engine.get_next_task()
    discarded = await engine.discard_task(UUID(first["id"]))
    second = await engine.get_next_task()

    assert discarded is not None
    assert discarded["status"] == "discarded"
    assert second is not None
    assert second["id"] == str(t1.id)
    assert second["id"] != str(t0.id)


@pytest.mark.asyncio
async def test_tc_sf_action_03_complete_changes_status_and_autocompletes_block():
    user, engine = await _create_user_and_engine("sf_action_03")
    block = await create_block(user.id, "Action complete")
    task = await create_task(block.id, "Task", "optional", 0)

    completed = await engine.complete_task(task.id)
    block_state = await get_block_by_id(block.id, user.id)

    assert completed is not None
    assert completed["status"] == "completed"
    assert block_state is not None
    assert block_state["is_completed"] is True


@pytest.mark.asyncio
async def test_tc_sf_action_04_postpone_moves_task_to_end_position():
    user, engine = await _create_user_and_engine("sf_action_04")
    block = await create_block(user.id, "Action postpone")

    t0 = await create_task(block.id, "Task 0", "optional", 0)
    await create_task(block.id, "Task 1", "optional", 1)

    postponed = await engine.postpone_task(t0.id)

    assert postponed is not None
    assert postponed["position"] == 2


@pytest.mark.asyncio
async def test_tc_sf_action_05_review_needed_detects_ignored_tasks_unit():
    _, engine = await _create_user_and_engine("sf_action_05")
    await engine.ignore_task(uuid4())

    assert await engine.is_review_needed() is True


@pytest.mark.asyncio
async def test_tc_sf_action_06_postpone_to_other_block_closes_source_if_empty():
    user, engine = await _create_user_and_engine("sf_action_06")
    source_block = await create_block(user.id, "Source")
    target_block = await create_block(user.id, "Target")

    moved_task = await create_task(source_block.id, "Move me", "optional", 0)
    await create_task(target_block.id, "Keep", "optional", 0)

    postponed = await engine.postpone_task(moved_task.id, target_block.id)
    source_state = await get_block_by_id(source_block.id, user.id)
    target_state = await get_block_by_id(target_block.id, user.id)

    assert postponed is not None
    assert postponed["block_id"] == str(target_block.id)
    assert source_state is not None
    assert source_state["is_completed"] is True
    assert target_state is not None
    assert target_state["is_completed"] is False


# ============================================================
# 6.5 Casos extremos
# ============================================================


@pytest.mark.asyncio
async def test_tc_sf_edge_01_max_attempts_returns_none_without_infinite_loop():
    user, engine = await _create_user_and_engine("sf_edge_01")
    await create_block(user.id, "Empty block")

    nxt = await engine.get_next_task()

    assert nxt is None


@pytest.mark.asyncio
async def test_tc_sf_edge_02_discard_ignored_tasks_discards_and_clears_pending():
    user, engine = await _create_user_and_engine("sf_edge_02")
    block = await create_block(user.id, "Discard ignored")

    t0 = await create_task(block.id, "T0", "optional", 0)
    t1 = await create_task(block.id, "T1", "optional", 1)
    t2 = await create_task(block.id, "T2", "optional", 2)

    await engine.ignore_task(t0.id)
    await engine.ignore_task(t1.id)
    await engine.ignore_task(t2.id)

    discarded_count = await engine.discard_ignored_tasks()

    async with SessionLocal() as session:
        result = await session.execute(
            select(Task).filter(Task.id.in_([t0.id, t1.id, t2.id]))
        )
        statuses = {task.status.value for task in result.scalars().all()}

    assert discarded_count == 3
    assert len(engine.pending_review_tasks) == 0
    assert statuses == {"discarded"}


@pytest.mark.asyncio
async def test_tc_sf_edge_03_review_again_resets_iteration_and_represents_ignored_unit():
    user, engine = await _create_user_and_engine("sf_edge_03")
    block = await create_block(user.id, "Review again")
    task = await create_task(block.id, "T", "optional", 0)

    first = await engine.get_next_task()
    await engine.ignore_task(task.id)

    review_payload = await engine.get_next_task()
    assert review_payload is not None
    assert review_payload.get("review_needed") is True

    await engine.review_again()
    second = await engine.get_next_task()

    assert first is not None
    assert second is not None
    assert first["id"] == str(task.id)
    assert second["id"] == str(task.id)


@pytest.mark.asyncio
async def test_tc_sf_edge_04_pending_review_is_returned_instead_of_none():
    user, engine = await _create_user_and_engine("sf_edge_04")
    block = await create_block(user.id, "Pending review fallback")
    task = await create_task(block.id, "T", "optional", 0)

    first = await engine.get_next_task()
    assert first is not None
    assert first["id"] == str(task.id)

    await engine.ignore_task(task.id)

    review_payload = await engine.get_next_task()
    assert review_payload is not None
    assert review_payload.get("review_needed") is True
    assert any(item["id"] == str(task.id) for item in review_payload["ignored_tasks"])


@pytest.mark.asyncio
async def test_tc_sf_edge_05_pending_review_persists_across_engine_instances():
    user, engine = await _create_user_and_engine("sf_edge_05")
    block = await create_block(user.id, "State persistence")
    task = await create_task(block.id, "T", "optional", 0)

    first = await engine.get_next_task()
    assert first is not None
    assert first["id"] == str(task.id)

    await engine.ignore_task(task.id)

    new_engine = SuperFocusEngine(user.id)
    review_payload = await new_engine.get_next_task()

    assert review_payload is not None
    assert review_payload.get("review_needed") is True
    assert any(item["id"] == str(task.id) for item in review_payload["ignored_tasks"])
