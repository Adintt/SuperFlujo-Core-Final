import uuid
from datetime import datetime, timezone
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from . import SessionLocal
from .models import (
    User,
    UserSettings,
    Block,
    Task,
    UserStatistics,
    ColumnTypeEnum,
    StatusEnum,
)

async def create_user(username, email, password_hash):
    async with SessionLocal() as db:
        user = User(
            id=uuid.uuid4(),
            username=username,
            email=email,
            password_hash=password_hash,
            created_at=datetime.now(timezone.utc),
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user


async def get_all_users():
    async with SessionLocal() as db:
        result = await db.execute(select(User))
        users = result.scalars().all()
        return users


async def create_block(user_id, name=None):
    async with SessionLocal() as db:
        block = Block(
            id=uuid.uuid4(),
            user_id=user_id,
            name=name,
            created_at=datetime.now(timezone.utc),
        )
        db.add(block)
        await db.commit()
        await db.refresh(block)
        return block


async def create_task(block_id, description, column_type, position):
    async with SessionLocal() as db:
        task = Task(
            id=uuid.uuid4(),
            block_id=block_id,
            description=description,
            column_type=ColumnTypeEnum(column_type),
            status=StatusEnum.active,
            position_in_column=position,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)
        return task


async def get_task(task_id):
    async with SessionLocal() as db:
        result = await db.execute(select(Task).filter(Task.id == task_id))
        task = result.scalar_one_or_none()
        return task


async def get_block(block_id):
    async with SessionLocal() as db:
        result = await db.execute(select(Block).filter(Block.id == block_id))
        block = result.scalar_one_or_none()
        return block


async def update_task_status(task_id, new_status):
    async with SessionLocal() as db:
        result = await db.execute(select(Task).filter(Task.id == task_id))
        task = result.scalar_one_or_none()
        if not task:
            raise ValueError("Task not found")
        task.status = StatusEnum(new_status)
        task.updated_at = datetime.now(timezone.utc)
        if new_status == "discarded":
            task.discarded_at = datetime.now(timezone.utc)
        elif task.discarded_at is not None:
            task.discarded_at = None
        await db.commit()
        await db.refresh(task)
        return task


async def change_task_block(task_id, new_block_id):
    async with SessionLocal() as db:
        result = await db.execute(select(Task).filter(Task.id == task_id))
        task = result.scalar_one_or_none()
        if not task:
            raise ValueError("Task not found")
        
        result = await db.execute(select(Block).filter(Block.id == new_block_id))
        block = result.scalar_one_or_none()
        if not block:
            raise ValueError("Target block not found")
        
        column_type = task.column_type
        result = await db.execute(
            select(func.max(Task.position_in_column)).filter(
                Task.block_id == new_block_id,
                Task.column_type == column_type,
            )
        )
        max_position = result.scalar_one()
        new_position = 0 if max_position is None else max_position + 1
        
        task.block_id = new_block_id
        task.position_in_column = new_position
        task.updated_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(task)
        return task


async def update_user_settings(settings_id, show_completed=None, delete_completed=None):
    async with SessionLocal() as db:
        result = await db.execute(select(UserSettings).filter(UserSettings.id == settings_id))
        settings = result.scalar_one_or_none()
        if not settings:
            raise ValueError("Settings not found")
        if show_completed is not None:
            settings.show_completed_blocks = show_completed
        if delete_completed is not None:
            settings.delete_completed_blocks = delete_completed
        settings.updated_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(settings)
        return settings


async def increment_user_statistics(
    stats_id, completed=False, discarded=False, reactivated=False
):
    async with SessionLocal() as db:
        result = await db.execute(select(UserStatistics).filter(UserStatistics.id == stats_id))
        stats = result.scalar_one_or_none()
        if not stats:
            raise ValueError("Statistics not found")
        if completed:
            stats.tasks_completed += 1
        if discarded:
            stats.tasks_discarded += 1
        if reactivated:
            stats.tasks_reactivated += 1
        await db.commit()
        await db.refresh(stats)
        return stats