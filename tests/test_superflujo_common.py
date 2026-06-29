import pytest
import pytest_asyncio
import asyncio
import os
from uuid import uuid4
from datetime import datetime
from superflujo_core import (
    create_user,
    create_block,
    create_task,
    change_task_status,
    change_task_block,
    update_task_fields,
    update_user_settings,
    increment_user_statistics,
    get_user_by_id,
    get_user_by_username_or_email,
    mark_block_as_completed,
    check_block_completion,
    get_block_by_id,
    get_task_count_in_column,
    get_tasks,
    initialize_new_user,
    get_settings,
    get_statistics,
    recalculate_statistics,
)
from db import engine, SessionLocal
from db.models import Base, User, UserSettings, UserStatistics, Block, Task
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError


# ============================================================
# 7.1 Integración básica (usuarios, bloques, tareas)
# ============================================================


@pytest.mark.asyncio
async def test_create_user_integration():
    """Test de integración: crear usuario y verificar en BD"""
    
    user = await create_user("integration_user", "integration@example.com", "securepassword")
    
    # Verificar a través de la API pública (no acceso directo a BD)
    assert user.username == "integration_user"
    assert user.email == "integration@example.com"
    assert user.password_hash is not None
    assert isinstance(user.created_at, datetime)
    
    # Verificar persistencia consultando la BD
    async with SessionLocal() as session:
        result = await session.execute(select(User).filter(User.id == user.id))
        db_user = result.scalar_one_or_none()
        assert db_user is not None
        assert db_user.username == "integration_user"


@pytest.mark.asyncio
async def test_create_block_integration():
    """Test de integración: crear bloque"""
    user = await create_user("test_user_block", "block@test.com", "password123")
    block = await create_block(user.id, "Integration Block")
    
    assert block.name == "Integration Block"
    assert block.user_id == user.id
    assert isinstance(block.created_at, datetime)
    assert block.is_completed is False
    
    # Verificar persistencia
    async with SessionLocal() as session:
        result = await session.execute(select(Block).filter(Block.id == block.id))
        db_block = result.scalar_one_or_none()
        assert db_block is not None
        assert db_block.name == "Integration Block"


@pytest.mark.asyncio
async def test_create_task_integration():
    """Test de integración: crear tarea"""
    user = await create_user("test_user_task", "task@test.com", "password123")
    block = await create_block(user.id, "Test Block")
    task = await create_task(block.id, "Integration Task", "optional", 0)
    
    assert task.description == "Integration Task"
    assert task.column_type.value == "optional"
    assert task.status.value == "active"
    assert task.position_in_column == 0
    
    # Verificar persistencia
    async with SessionLocal() as session:
        result = await session.execute(select(Task).filter(Task.id == task.id))
        db_task = result.scalar_one_or_none()
        assert db_task is not None
        assert db_task.description == "Integration Task"


@pytest.mark.asyncio
async def test_change_task_status_integration():
    """Test de integración: cambiar estado de tarea"""
    user = await create_user("test_user_status", "status@test.com", "password123")
    block = await create_block(user.id, "Test Block")
    task = await create_task(block.id, "Test Task", "optional", 0)
    
    updated_task = await change_task_status(task.id, "completed")
    assert updated_task.status.value == "completed"
    
    # Verificar persistencia
    async with SessionLocal() as session:
        result = await session.execute(select(Task).filter(Task.id == task.id))
        db_task = result.scalar_one_or_none()
        assert db_task.status.value == "completed"


@pytest.mark.asyncio
async def test_change_task_block_integration():
    """Test de integración: cambiar bloque de tarea"""
    user = await create_user("test_user_move", "move@test.com", "password123")
    block1 = await create_block(user.id, "Block 1")
    block2 = await create_block(user.id, "Block 2")
    task = await create_task(block1.id, "Test Task", "optional", 0)
    
    updated_task = await change_task_block(task.id, block2.id)
    assert updated_task.block_id == block2.id
    
    # Verificar persistencia
    async with SessionLocal() as session:
        result = await session.execute(select(Task).filter(Task.id == task.id))
        db_task = result.scalar_one_or_none()
        assert db_task.block_id == block2.id


    # ============================================================
    # 7.2 Validaciones de entrada
    # ============================================================


@pytest.mark.asyncio
async def test_create_user_validation():
    """Test de validaciones - no requiere BD"""
    with pytest.raises(ValueError, match="Username, email, and password are required"):
        await create_user("", "test@example.com", "password")


@pytest.mark.asyncio
async def test_create_task_validation():
    """Test de validaciones"""
    user = await create_user("test_validation", "validation@test.com", "password123")
    block = await create_block(user.id, "Validation Block")
    
    with pytest.raises(ValueError, match="column_type must be 'optional' or 'non_negotiable'"):
        await create_task(block.id, "Test Task", "invalid", 0)


# ============================================================
# 7.3 Reglas de posición y orden de tareas
# ============================================================


@pytest.mark.asyncio
async def test_position_is_monotonic_after_delete_gap():
    """Al crear tras borrar una tarea intermedia, la nueva posición usa max+1 (no rellena huecos)."""
    user = await create_user("test_user_pos_gap", "posgap@test.com", "password123")
    block = await create_block(user.id, "Position Gap Block")

    task0 = await create_task(block.id, "Task 0", "optional", 0)
    task1 = await create_task(block.id, "Task 1", "optional", 1)
    task2 = await create_task(block.id, "Task 2", "optional", 2)

    async with SessionLocal() as session:
        result = await session.execute(select(Task).filter(Task.id == task1.id))
        to_delete = result.scalar_one_or_none()
        assert to_delete is not None
        await session.delete(to_delete)
        await session.commit()

    task3 = await create_task(block.id, "Task 3", "optional", 3)

    assert task0.position_in_column == 0
    assert task2.position_in_column == 2
    assert task3.position_in_column == 3


@pytest.mark.asyncio
async def test_position_recalculated_when_column_changes():
    """Al mover una tarea de columna, su posición se recalcula como max+1 en columna destino."""
    user = await create_user("test_user_col_change", "colchange@test.com", "password123")
    block = await create_block(user.id, "Column Change Block")

    destination_0 = await create_task(block.id, "NN 0", "non_negotiable", 0)
    destination_1 = await create_task(block.id, "NN 1", "non_negotiable", 1)
    source_task = await create_task(block.id, "OPT source", "optional", 0)

    updated = await update_task_fields(
        source_task.id,
        user.id,
        column_type="non_negotiable",
    )

    assert destination_0.position_in_column == 0
    assert destination_1.position_in_column == 1
    assert updated is not None
    assert updated["column_type"] == "non_negotiable"
    assert updated["position"] == 2


# ============================================================
# 7.4 Restricciones de unicidad de usuario
# ============================================================


@pytest.mark.asyncio
async def test_create_user_duplicate_username_raises_error():
    suffix = uuid4().hex[:8]
    username = f"dup_user_{suffix}"
    await create_user(username, f"{suffix}_1@example.com", "password123")

    with pytest.raises(IntegrityError):
        await create_user(username, f"{suffix}_2@example.com", "password123")


@pytest.mark.asyncio
async def test_create_user_duplicate_email_raises_error():
    suffix = uuid4().hex[:8]
    email = f"dup_email_{suffix}@example.com"
    await create_user(f"{suffix}_user_1", email, "password123")

    with pytest.raises(IntegrityError):
        await create_user(f"{suffix}_user_2", email, "password123")


@pytest.mark.asyncio
async def test_create_user_validation_rejects_empty_email_and_password():
    with pytest.raises(ValueError, match="Username, email, and password are required"):
        await create_user("test_empty_email", "", "password123")

    with pytest.raises(ValueError, match="Username, email, and password are required"):
        await create_user("test_empty_password", "empty_password@test.com", "")


# ============================================================
# 7.5 Consultas de usuario
# ============================================================


@pytest.mark.asyncio
async def test_get_user_by_id_integration():
    suffix = uuid4().hex[:8]
    created = await create_user(
        f"user_by_id_{suffix}",
        f"user_by_id_{suffix}@example.com",
        "password123",
    )

    fetched = await get_user_by_id(created.id)

    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.username == created.username
    assert fetched.email == created.email


@pytest.mark.asyncio
async def test_get_user_by_username_or_email_integration():
    suffix = uuid4().hex[:8]
    created = await create_user(
        f"lookup_user_{suffix}",
        f"lookup_user_{suffix}@example.com",
        "password123",
    )

    by_username = await get_user_by_username_or_email(created.username, "nope@example.com")
    by_email = await get_user_by_username_or_email("unknown_user", created.email)

    assert by_username is not None
    assert by_username.id == created.id
    assert by_email is not None
    assert by_email.id == created.id


# ============================================================
# 7.6 Gestión de bloques
# ============================================================


@pytest.mark.asyncio
async def test_create_block_without_name_none():
    suffix = uuid4().hex[:8]
    user = await create_user(f"block_none_{suffix}", f"block_none_{suffix}@example.com", "password123")

    block = await create_block(user.id, None)

    assert block.name is None
    assert block.user_id == user.id
    assert block.is_completed is False


@pytest.mark.asyncio
async def test_mark_block_as_completed():
    suffix = uuid4().hex[:8]
    user = await create_user(f"block_done_{suffix}", f"block_done_{suffix}@example.com", "password123")
    block = await create_block(user.id, "Block to Complete")

    await mark_block_as_completed(block.id)
    updated_block = await get_block_by_id(block.id, user.id)

    assert updated_block is not None
    assert updated_block["is_completed"] is True


@pytest.mark.asyncio
async def test_block_auto_completion_when_all_tasks_finished():
    suffix = uuid4().hex[:8]
    user = await create_user(f"auto_block_{suffix}", f"auto_block_{suffix}@example.com", "password123")
    block = await create_block(user.id, "Auto Completion Block")
    task_a = await create_task(block.id, "Task A", "optional", 0)
    task_b = await create_task(block.id, "Task B", "optional", 1)

    await change_task_status(task_a.id, "completed")
    await change_task_status(task_b.id, "discarded")

    is_complete = await check_block_completion(block.id)
    if is_complete:
        await mark_block_as_completed(block.id)

    updated_block = await get_block_by_id(block.id, user.id)
    assert is_complete is True
    assert updated_block is not None
    assert updated_block["is_completed"] is True


@pytest.mark.asyncio
async def test_block_not_auto_completed_if_active_tasks_remain():
    suffix = uuid4().hex[:8]
    user = await create_user(f"auto_block_no_{suffix}", f"auto_block_no_{suffix}@example.com", "password123")
    block = await create_block(user.id, "No Auto Completion Block")
    task_a = await create_task(block.id, "Task A", "optional", 0)
    await create_task(block.id, "Task B", "optional", 1)

    await change_task_status(task_a.id, "completed")

    is_complete = await check_block_completion(block.id)
    if is_complete:
        await mark_block_as_completed(block.id)

    updated_block = await get_block_by_id(block.id, user.id)
    assert is_complete is False
    assert updated_block is not None
    assert updated_block["is_completed"] is False


# ============================================================
# 7.7 Gestión de tareas
# ============================================================


@pytest.mark.asyncio
async def test_create_task_non_negotiable_integration():
    suffix = uuid4().hex[:8]
    user = await create_user(f"task_nn_{suffix}", f"task_nn_{suffix}@example.com", "password123")
    block = await create_block(user.id, "NN Block")

    task = await create_task(block.id, "Non Negotiable Task", "non_negotiable", 0)

    assert task.column_type.value == "non_negotiable"
    assert task.status.value == "active"
    assert task.position_in_column == 0


@pytest.mark.asyncio
async def test_position_autoincrement_in_same_column():
    suffix = uuid4().hex[:8]
    user = await create_user(f"task_pos_{suffix}", f"task_pos_{suffix}@example.com", "password123")
    block = await create_block(user.id, "Position Block")

    pos0 = await get_task_count_in_column(block.id, "optional")
    task0 = await create_task(block.id, "Task 0", "optional", pos0)
    pos1 = await get_task_count_in_column(block.id, "optional")
    task1 = await create_task(block.id, "Task 1", "optional", pos1)

    assert task0.position_in_column == 0
    assert task1.position_in_column == 1


@pytest.mark.asyncio
async def test_change_task_status_to_discarded_integration():
    suffix = uuid4().hex[:8]
    user = await create_user(f"task_discard_{suffix}", f"task_discard_{suffix}@example.com", "password123")
    block = await create_block(user.id, "Discard Block")
    task = await create_task(block.id, "Discard me", "optional", 0)

    updated = await change_task_status(task.id, "discarded")

    assert updated.status.value == "discarded"
    assert updated.discarded_at is not None


# ============================================================
# 7.8 Aislamiento entre usuarios
# ============================================================


@pytest.mark.asyncio
async def test_task_isolation_between_users():
    suffix = uuid4().hex[:8]
    user_1 = await create_user(f"isol_u1_{suffix}", f"isol_u1_{suffix}@example.com", "password123")
    user_2 = await create_user(f"isol_u2_{suffix}", f"isol_u2_{suffix}@example.com", "password123")

    block_1 = await create_block(user_1.id, "User 1 Block")
    block_2 = await create_block(user_2.id, "User 2 Block")

    await create_task(block_1.id, "Task User 1", "optional", 0)
    task_user_2 = await create_task(block_2.id, "Task User 2", "optional", 0)

    tasks_user_1 = await get_tasks(user_1.id)

    assert len(tasks_user_1) == 1
    assert tasks_user_1[0]["description"] == "Task User 1"
    assert all(task["id"] != task_user_2.id for task in tasks_user_1)


# ============================================================
# 7.9 Settings y estadísticas
# ============================================================


@pytest.mark.asyncio
async def test_default_settings_created_for_new_user_flow():
    suffix = uuid4().hex[:8]
    user = await create_user(f"settings_user_{suffix}", f"settings_user_{suffix}@example.com", "password123")
    await initialize_new_user(user.id)

    settings = await get_settings(user.id)
    stats = await get_statistics(user.id)

    assert settings is not None
    assert settings["show_completed_blocks"] is False
    assert settings["delete_completed_blocks"] is False
    assert stats is not None
    assert stats["tasks_completed"] == 0
    assert stats["tasks_discarded"] == 0
    assert stats["tasks_reactivated"] == 0


@pytest.mark.asyncio
async def test_update_user_settings_integration():
    suffix = uuid4().hex[:8]
    user = await create_user(f"update_set_{suffix}", f"update_set_{suffix}@example.com", "password123")
    await initialize_new_user(user.id)
    settings = await get_settings(user.id)
    assert settings is not None

    updated = await update_user_settings(
        settings["id"],
        show_completed=True,
        delete_completed=True,
    )

    assert updated.show_completed_blocks is True
    assert updated.delete_completed_blocks is True


@pytest.mark.asyncio
async def test_increment_user_statistics_integration():
    suffix = uuid4().hex[:8]
    user = await create_user(f"stats_inc_{suffix}", f"stats_inc_{suffix}@example.com", "password123")
    await initialize_new_user(user.id)
    stats = await get_statistics(user.id)
    assert stats is not None

    updated = await increment_user_statistics(
        stats["id"],
        completed=True,
        discarded=True,
        reactivated=True,
    )

    assert updated.tasks_completed == 1
    assert updated.tasks_discarded == 1
    assert updated.tasks_reactivated == 1


@pytest.mark.asyncio
async def test_recalculate_statistics_from_database():
    suffix = uuid4().hex[:8]
    user = await create_user(f"stats_recalc_{suffix}", f"stats_recalc_{suffix}@example.com", "password123")
    await initialize_new_user(user.id)

    block = await create_block(user.id, "Stats Block")
    task_completed = await create_task(block.id, "Task Completed", "optional", 0)
    task_discarded = await create_task(block.id, "Task Discarded", "optional", 1)

    await change_task_status(task_completed.id, "completed")
    await change_task_status(task_discarded.id, "discarded")

    recalculated = await recalculate_statistics(user.id)

    assert recalculated is not None
    assert recalculated["tasks_completed"] == 1
    assert recalculated["tasks_discarded"] == 1