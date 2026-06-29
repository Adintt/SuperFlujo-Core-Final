import bcrypt
from uuid import uuid4, UUID
from datetime import datetime, timezone
from typing import Optional, List
from dataclasses import dataclass
from db import db, SessionLocal
from db.models import (
    User,
    UserSettings,
    UserStatistics,
    Block,
    Task,
    SuperFocusState,
    StatusEnum,
    ColumnTypeEnum,
)
from sqlalchemy import select, and_, or_, func


# ---------------------------------------------------------------------------
# Lightweight user value object (avoids exposing ORM models to consumers)
# ---------------------------------------------------------------------------


@dataclass
class UserInfo:
    """Representación ligera de un usuario, sin dependencias ORM."""

    id: UUID
    username: str
    email: str
    created_at: datetime
    password_hash: str = ""


# ---------------------------------------------------------------------------
# Existing CRUD wrappers (unchanged public API)
# ---------------------------------------------------------------------------


async def create_user(username: str, email: str, plain_password: str):
    if not username or not email or not plain_password:
        raise ValueError("Username, email, and password are required")
    if len(plain_password) < 6:
        raise ValueError("Password must be at least 6 characters")
    password_hash = bcrypt.hashpw(plain_password.encode(), bcrypt.gensalt()).decode()
    return await db.create_user(username, email, password_hash)


async def create_block(user_id: UUID, name: Optional[str] = None):
    normalized_name = name.strip() if isinstance(name, str) else name

    if normalized_name:
        existing_blocks = await get_blocks(user_id, include_completed=True)
        normalized_lower = normalized_name.lower()
        for block in existing_blocks:
            current_name = (block.get("name") or "").strip().lower()
            if current_name == normalized_lower:
                raise ValueError("Ya existe un bloque con ese nombre")

    return await db.create_block(user_id, normalized_name)


async def create_task(
    block_id: UUID, description: str, column_type: str, position: int
):
    if column_type not in ["optional", "non_negotiable"]:
        raise ValueError("column_type must be 'optional' or 'non_negotiable'")
    if position < 0:
        raise ValueError("position must be non-negative")
    if not description:
        raise ValueError("description is required")
    return await db.create_task(block_id, description, column_type, position)


async def change_task_status(task_id: UUID, new_status: str):
    if new_status not in ["active", "completed", "discarded"]:
        raise ValueError("Invalid status")
    return await db.update_task_status(task_id, new_status)


async def change_task_block(task_id: UUID, new_block_id: UUID):
    return await db.change_task_block(task_id, new_block_id)


async def update_user_settings(
    settings_id,
    show_completed: Optional[bool] = None,
    delete_completed: Optional[bool] = None,
):
    return await db.update_user_settings(settings_id, show_completed, delete_completed)


async def increment_user_statistics(
    stats_id, completed=False, discarded=False, reactivated=False
):
    return await db.increment_user_statistics(
        stats_id, completed, discarded, reactivated
    )


# ---------------------------------------------------------------------------
# User queries
# ---------------------------------------------------------------------------


def _user_to_info(user: User) -> UserInfo:
    return UserInfo(
        id=user.id,
        username=user.username,
        email=user.email,
        created_at=user.created_at,
        password_hash=user.password_hash,
    )


async def get_user_by_id(user_id: UUID) -> Optional[UserInfo]:
    """Devuelve el usuario con ese ID, o None si no existe."""
    async with SessionLocal() as session:
        result = await session.execute(select(User).filter(User.id == user_id))
        user = result.scalar_one_or_none()
        return _user_to_info(user) if user else None


async def get_user_by_username(username: str) -> Optional[UserInfo]:
    """Devuelve el usuario con ese nombre de usuario, o None si no existe."""
    async with SessionLocal() as session:
        result = await session.execute(select(User).filter(User.username == username))
        user = result.scalar_one_or_none()
        return _user_to_info(user) if user else None


async def get_user_by_username_or_email(
    username: str, email: str
) -> Optional[UserInfo]:
    """Devuelve el primer usuario que coincida con username o email, o None."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(User).filter(or_(User.username == username, User.email == email))
        )
        user = result.scalar_one_or_none()
        return _user_to_info(user) if user else None


async def initialize_new_user(user_id: UUID) -> None:
    """Crea la configuración inicial, estadísticas y primer bloque para un usuario nuevo."""
    async with SessionLocal() as session:
        session.add(
            UserSettings(
                user_id=user_id,
                show_completed_blocks=False,
                delete_completed_blocks=False,
            )
        )
        session.add(
            UserStatistics(
                user_id=user_id,
                tasks_completed=0,
                tasks_discarded=0,
                tasks_reactivated=0,
            )
        )
        session.add(
            Block(
                user_id=user_id,
                name="Bloque 1",
                is_completed=False,
            )
        )
        await session.commit()


# ---------------------------------------------------------------------------
# Block queries
# ---------------------------------------------------------------------------


def _block_to_dict(b: Block) -> dict:
    return {
        "id": b.id,
        "user_id": b.user_id,
        "name": b.name,
        "created_at": b.created_at,
        "is_completed": b.is_completed,
    }


async def get_blocks(user_id: UUID, include_completed: bool = False) -> List[dict]:
    """Devuelve los bloques del usuario, ordenados por fecha de creación."""
    async with SessionLocal() as session:
        query = select(Block).filter(Block.user_id == user_id)
        if not include_completed:
            query = query.filter(Block.is_completed == False)
        query = query.order_by(Block.created_at)
        result = await session.execute(query)
        return [_block_to_dict(b) for b in result.scalars().all()]


async def get_block_by_id(block_id: UUID, user_id: UUID) -> Optional[dict]:
    """Devuelve el bloque con ese ID si pertenece al usuario, o None."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(Block).filter(and_(Block.id == block_id, Block.user_id == user_id))
        )
        b = result.scalar_one_or_none()
        return _block_to_dict(b) if b else None


async def get_next_available_block(user_id: UUID) -> Optional[dict]:
    """Devuelve el bloque activo más reciente del usuario, o None si no hay ninguno."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(Block)
            .filter(and_(Block.user_id == user_id, Block.is_completed == False))
            .order_by(Block.created_at.desc())
        )
        b = result.scalars().first()
        return _block_to_dict(b) if b else None


async def mark_block_as_completed(block_id: UUID) -> None:
    """Marca un bloque como completado."""
    async with SessionLocal() as session:
        result = await session.execute(select(Block).filter(Block.id == block_id))
        block = result.scalar_one_or_none()
        if block:
            block.is_completed = True
            await session.commit()


async def check_block_completion(block_id: UUID) -> bool:
    """Devuelve True si el bloque no tiene tareas activas."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(Task).filter(
                and_(Task.block_id == block_id, Task.status == StatusEnum.active)
            )
        )
        return len(result.scalars().all()) == 0


# ---------------------------------------------------------------------------
# Task queries
# ---------------------------------------------------------------------------


def _task_to_dict(task: Task, block_name: Optional[str]) -> dict:
    return {
        "id": task.id,
        "block_id": task.block_id,
        "block_name": block_name,
        "description": task.description,
        "column_type": task.column_type.value,
        "status": task.status.value,
        "position": task.position_in_column,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
    }


async def get_tasks(user_id: UUID, status_filter: Optional[str] = None) -> List[dict]:
    """Devuelve todas las tareas del usuario con nombre de bloque incluido."""
    async with SessionLocal() as session:
        query = select(Task, Block).join(Block).filter(Block.user_id == user_id)
        if status_filter:
            query = query.filter(Task.status == StatusEnum(status_filter))
        query = query.order_by(
            Block.created_at,
            Task.position_in_column,
            Task.created_at,
            Task.id,
        )
        result = await session.execute(query)
        return [_task_to_dict(task, block.name) for task, block in result.all()]


async def get_block_tasks(block_id: UUID, user_id: UUID) -> Optional[List[dict]]:
    """Devuelve las tareas de un bloque si pertenece al usuario, o None si no existe."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(Block).filter(and_(Block.id == block_id, Block.user_id == user_id))
        )
        block = result.scalar_one_or_none()
        if not block:
            return None
        result = await session.execute(
            select(Task)
            .filter(Task.block_id == block_id)
            .order_by(Task.column_type, Task.position_in_column, Task.created_at, Task.id)
        )
        return [_task_to_dict(t, block.name) for t in result.scalars().all()]


async def get_task_by_id(task_id: UUID, user_id: UUID) -> Optional[dict]:
    """Devuelve la tarea si pertenece al usuario, comprobando propiedad por su bloque."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(Task, Block)
            .join(Block)
            .filter(and_(Task.id == task_id, Block.user_id == user_id))
        )
        row = result.one_or_none()
        if not row:
            return None
        task, block = row
        return _task_to_dict(task, block.name)


async def get_task_count_in_column(block_id: UUID, column_type: str) -> int:
    """Devuelve la siguiente posición disponible en bloque/columna usando max(position)+1."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(func.max(Task.position_in_column)).filter(
                and_(
                    Task.block_id == block_id,
                    Task.column_type == ColumnTypeEnum(column_type),
                )
            )
        )
        max_position = result.scalar_one()
        if max_position is None:
            return 0
        return max_position + 1


async def update_task_fields(
    task_id: UUID,
    user_id: UUID,
    description: Optional[str] = None,
    status: Optional[str] = None,
    column_type: Optional[str] = None,
) -> Optional[dict]:
    """
    Actualiza los campos de una tarea y devuelve el dict actualizado.
    El dict incluye la clave 'was_discarded' que indica si el estado anterior era 'discarded'.
    Devuelve None si la tarea no existe o no pertenece al usuario.
    """
    async with SessionLocal() as session:
        result = await session.execute(
            select(Task, Block)
            .join(Block)
            .filter(and_(Task.id == task_id, Block.user_id == user_id))
        )
        row = result.one_or_none()
        if not row:
            return None
        task, block = row
        was_discarded = task.status == StatusEnum.discarded
        if description is not None:
            task.description = description
        if status is not None:
            task.status = StatusEnum(status)
        if column_type is not None:
            new_column_type = ColumnTypeEnum(column_type)
            if new_column_type != task.column_type:
                position_result = await session.execute(
                    select(func.max(Task.position_in_column)).filter(
                        and_(
                            Task.block_id == task.block_id,
                            Task.column_type == new_column_type,
                            Task.id != task.id,
                        )
                    )
                )
                max_position = position_result.scalar_one()
                task.position_in_column = 0 if max_position is None else max_position + 1
            task.column_type = new_column_type
        task.updated_at = datetime.now(timezone.utc)
        await session.commit()
        await session.refresh(task)
        d = _task_to_dict(task, block.name)
        d["was_discarded"] = was_discarded
        return d


async def delete_task_permanently(task_id: UUID, user_id: UUID) -> Optional[str]:
    """
    Elimina la tarea de forma permanente.
    Devuelve el estado anterior ('active', 'completed', 'discarded') o None si no existe.
    """
    async with SessionLocal() as session:
        result = await session.execute(
            select(Task)
            .join(Block)
            .filter(and_(Task.id == task_id, Block.user_id == user_id))
        )
        task = result.scalar_one_or_none()
        if not task:
            return None

        state_result = await session.execute(
            select(SuperFocusState).filter(SuperFocusState.user_id == user_id)
        )
        state = state_result.scalar_one_or_none()
        if state:
            task_id_str = str(task_id)
            if state.current_task_id == task_id:
                state.current_task_id = None

            presented = state.presented_task_ids or []
            pending_review = state.pending_review_task_ids or []
            state.presented_task_ids = [
                current_id
                for current_id in presented
                if str(current_id) != task_id_str
            ]
            state.pending_review_task_ids = [
                current_id
                for current_id in pending_review
                if str(current_id) != task_id_str
            ]

        old_status = task.status.value
        await session.delete(task)
        await session.commit()
        return old_status


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


def _settings_to_dict(s: UserSettings) -> dict:
    return {
        "id": s.id,
        "user_id": s.user_id,
        "show_completed_blocks": s.show_completed_blocks,
        "delete_completed_blocks": s.delete_completed_blocks,
        "updated_at": s.updated_at,
    }


async def get_settings(user_id: UUID) -> Optional[dict]:
    """Devuelve la configuración del usuario, o None si no existe."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(UserSettings).filter(UserSettings.user_id == user_id)
        )
        s = result.scalar_one_or_none()
        return _settings_to_dict(s) if s else None


async def update_settings_for_user(
    user_id: UUID,
    show_completed: Optional[bool] = None,
    delete_completed: Optional[bool] = None,
) -> Optional[dict]:
    """Actualiza la configuración del usuario y devuelve el dict actualizado."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(UserSettings).filter(UserSettings.user_id == user_id)
        )
        s = result.scalar_one_or_none()
        if not s:
            return None
        if show_completed is not None:
            s.show_completed_blocks = show_completed
        if delete_completed is not None:
            s.delete_completed_blocks = delete_completed
        s.updated_at = datetime.now(timezone.utc)
        await session.commit()
        await session.refresh(s)
        return _settings_to_dict(s)


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------


def _stats_to_dict(s: UserStatistics) -> dict:
    return {
        "id": s.id,
        "user_id": s.user_id,
        "tasks_completed": s.tasks_completed,
        "tasks_discarded": s.tasks_discarded,
        "tasks_reactivated": s.tasks_reactivated,
    }


async def get_statistics(user_id: UUID) -> Optional[dict]:
    """Devuelve las estadísticas del usuario, o None si no existen."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(UserStatistics).filter(UserStatistics.user_id == user_id)
        )
        s = result.scalar_one_or_none()
        return _stats_to_dict(s) if s else None


async def recalculate_statistics(user_id: UUID) -> Optional[dict]:
    """Recalcula las estadísticas contando las tareas reales en BD."""
    async with SessionLocal() as session:
        completed_count = len(
            (
                await session.execute(
                    select(Task)
                    .join(Block)
                    .filter(
                        and_(
                            Block.user_id == user_id,
                            Task.status == StatusEnum.completed,
                        )
                    )
                )
            )
            .scalars()
            .all()
        )

        discarded_count = len(
            (
                await session.execute(
                    select(Task)
                    .join(Block)
                    .filter(
                        and_(
                            Block.user_id == user_id,
                            Task.status == StatusEnum.discarded,
                        )
                    )
                )
            )
            .scalars()
            .all()
        )

        result = await session.execute(
            select(UserStatistics).filter(UserStatistics.user_id == user_id)
        )
        stats = result.scalar_one_or_none()
        if not stats:
            return None
        stats.tasks_completed = completed_count
        stats.tasks_discarded = discarded_count
        await session.commit()
        await session.refresh(stats)
        return _stats_to_dict(stats)


async def record_task_completed(user_id: UUID) -> None:
    """Incrementa el contador de tareas completadas del usuario."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(UserStatistics).filter(UserStatistics.user_id == user_id)
        )
        stats = result.scalar_one_or_none()
        if stats:
            stats.tasks_completed += 1
            await session.commit()


async def record_task_discarded(user_id: UUID) -> None:
    """Incrementa el contador de tareas descartadas del usuario."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(UserStatistics).filter(UserStatistics.user_id == user_id)
        )
        stats = result.scalar_one_or_none()
        if stats:
            stats.tasks_discarded += 1
            await session.commit()


async def record_task_reactivated(user_id: UUID) -> None:
    """Incrementa el contador de tareas reactivadas del usuario."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(UserStatistics).filter(UserStatistics.user_id == user_id)
        )
        stats = result.scalar_one_or_none()
        if stats:
            stats.tasks_reactivated += 1
            await session.commit()


async def adjust_discarded_count(user_id: UUID, delta: int) -> None:
    """Ajusta el contador de tareas descartadas en `delta` unidades (puede ser negativo)."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(UserStatistics).filter(UserStatistics.user_id == user_id)
        )
        stats = result.scalar_one_or_none()
        if stats:
            stats.tasks_discarded = max(0, stats.tasks_discarded + delta)
            await session.commit()
