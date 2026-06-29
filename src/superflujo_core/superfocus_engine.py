"""
Motor del algoritmo SuperFocus para circulación de tareas.
Encapsula toda la lógica de negocio del flujo SuperFocus.
"""

from typing import Optional, List, Dict
from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy import select, and_, func, case
from sqlalchemy.exc import IntegrityError
from db import SessionLocal
from db.models import Block, Task, StatusEnum, ColumnTypeEnum, SuperFocusState


class SuperFocusEngine:
    """Motor del algoritmo SuperFocus con estado persistente por usuario."""

    def __init__(self, user_id: UUID):
        self.user_id = user_id
        self.current_block_index = 0
        self.current_column = ColumnTypeEnum.optional
        self.current_block_id: Optional[UUID] = None
        self.current_task_id: Optional[UUID] = None
        self.presented_tasks_in_block: set[UUID] = set()
        self.pending_review_tasks: set[UUID] = set()
        self.worked_in_current_iteration: bool = False

    async def _get_or_create_state(self, db) -> SuperFocusState:
        result = await db.execute(
            select(SuperFocusState).filter(SuperFocusState.user_id == self.user_id)
        )
        state = result.scalar_one_or_none()
        if state:
            return state

        state = SuperFocusState(
            user_id=self.user_id,
            current_block_index=0,
            current_block_id=None,
            current_task_id=None,
            presented_task_ids=[],
            pending_review_task_ids=[],
            worked_in_current_iteration=False,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(state)
        try:
            await db.commit()
            await db.refresh(state)
            return state
        except IntegrityError:
            await db.rollback()
            result = await db.execute(
                select(SuperFocusState).filter(SuperFocusState.user_id == self.user_id)
            )
            existing_state = result.scalar_one_or_none()
            if existing_state:
                return existing_state
            raise

    def _load_state_from_row(self, state: SuperFocusState) -> None:
        self.current_block_index = state.current_block_index or 0
        self.current_block_id = state.current_block_id
        self.current_task_id = state.current_task_id
        self.presented_tasks_in_block = {
            UUID(task_id) for task_id in (state.presented_task_ids or [])
        }
        self.pending_review_tasks = {
            UUID(task_id) for task_id in (state.pending_review_task_ids or [])
        }
        self.worked_in_current_iteration = bool(state.worked_in_current_iteration)

    async def _load_state(self, db) -> SuperFocusState:
        state = await self._get_or_create_state(db)
        self._load_state_from_row(state)
        return state

    async def _persist_state(self, db, state: SuperFocusState) -> None:
        state.current_block_index = self.current_block_index
        state.current_block_id = self.current_block_id
        state.current_task_id = self.current_task_id
        state.presented_task_ids = [
            str(task_id)
            for task_id in sorted(self.presented_tasks_in_block, key=lambda item: str(item))
        ]
        state.pending_review_task_ids = [
            str(task_id)
            for task_id in sorted(self.pending_review_tasks, key=lambda item: str(item))
        ]
        state.worked_in_current_iteration = self.worked_in_current_iteration
        state.updated_at = datetime.now(timezone.utc)
        await db.commit()

    async def get_next_task(self) -> Optional[Dict]:
        """
        Obtiene la siguiente tarea según el algoritmo SuperFocus.

        Reglas:
        1. Priorizar tareas no-negociables si existen en el bloque actual.
        2. Si no hay no-negociables, mostrar tareas opcionales.
        3. Circular por bloques en orden de creación.
        4. Mantener registro de tareas presentadas para evitar repetición.
        """
        async with SessionLocal() as db:
            state = await self._load_state(db)

            result = await db.execute(
                select(Block)
                .filter(
                    and_(
                        Block.user_id == self.user_id,
                        Block.is_completed == False,
                    )
                )
                .order_by(Block.created_at)
            )
            blocks = result.scalars().all()

            if not blocks:
                self.current_block_index = 0
                self.current_block_id = None
                self.current_task_id = None
                self.presented_tasks_in_block.clear()
                self.pending_review_tasks.clear()
                self.worked_in_current_iteration = False
                await self._persist_state(db, state)
                return None

            blocks_by_id = {block.id: block for block in blocks}

            if self.current_task_id:
                result = await db.execute(
                    select(Task)
                    .join(Block, Block.id == Task.block_id)
                    .filter(
                        and_(
                            Task.id == self.current_task_id,
                            Task.status == StatusEnum.active,
                            Block.user_id == self.user_id,
                            Block.is_completed == False,
                        )
                    )
                )
                current_task = result.scalar_one_or_none()
                if current_task and current_task.block_id in blocks_by_id and current_task.id not in self.pending_review_tasks:
                    self.current_block_id = current_task.block_id
                    self.presented_tasks_in_block.add(current_task.id)
                    await self._persist_state(db, state)
                    return self._task_to_dict(current_task, blocks_by_id[current_task.block_id])
                self.current_task_id = None

            if self.pending_review_tasks and not self.worked_in_current_iteration:
                result = await db.execute(
                    select(Task)
                    .filter(
                        and_(
                            Task.id.in_(self.pending_review_tasks),
                            Task.status == StatusEnum.active,
                            Task.block_id.in_(blocks_by_id.keys()),
                        )
                    )
                    .order_by(Task.position_in_column, Task.created_at, Task.id)
                )
                pending_tasks = result.scalars().all()
                self.pending_review_tasks = {task.id for task in pending_tasks}
                ignored_tasks = [
                    self._task_to_dict(task, blocks_by_id[task.block_id])
                    for task in pending_tasks
                    if task.block_id in blocks_by_id
                ]
                if ignored_tasks:
                    self.current_task_id = None
                    payload = {
                        "review_needed": True,
                        "ignored_tasks": ignored_tasks,
                    }
                    await self._persist_state(db, state)
                    return payload

            attempts = 0
            max_attempts = len(blocks) * 3

            while attempts < max_attempts:
                block = blocks[self.current_block_index % len(blocks)]
                self.current_block_id = block.id

                task = await self._get_task_from_block(
                    db, block.id, ColumnTypeEnum.non_negotiable
                )
                if task:
                    self.current_column = ColumnTypeEnum.non_negotiable
                    self.current_task_id = task.id
                    self.presented_tasks_in_block.add(task.id)
                    payload = self._task_to_dict(task, block)
                    await self._persist_state(db, state)
                    return payload

                task = await self._get_task_from_block(
                    db, block.id, ColumnTypeEnum.optional
                )
                if task:
                    self.current_column = ColumnTypeEnum.optional
                    self.current_task_id = task.id
                    self.presented_tasks_in_block.add(task.id)
                    payload = self._task_to_dict(task, block)
                    await self._persist_state(db, state)
                    return payload

                active_tasks = await self._get_active_tasks_in_block(db, block.id)

                if not active_tasks:
                    self._advance_to_next_block()
                    attempts += 1
                    continue

                if not self.worked_in_current_iteration:
                    self.current_task_id = None
                    self.pending_review_tasks = {task.id for task in active_tasks}
                    payload = {
                        "review_needed": True,
                        "ignored_tasks": [
                            self._task_to_dict(task, block) for task in active_tasks
                        ],
                    }
                    await self._persist_state(db, state)
                    return payload

                self.presented_tasks_in_block.clear()
                self.pending_review_tasks.clear()
                self.current_task_id = None
                self.worked_in_current_iteration = False
                attempts += 1

            for block in blocks:
                active_tasks = await self._get_active_tasks_in_block(db, block.id)
                if active_tasks:
                    self.current_block_id = block.id
                    self.current_task_id = None
                    self.pending_review_tasks = {task.id for task in active_tasks}
                    payload = {
                        "review_needed": True,
                        "ignored_tasks": [
                            self._task_to_dict(task, block) for task in active_tasks
                        ],
                    }
                    await self._persist_state(db, state)
                    return payload

            await self._persist_state(db, state)
            return None

    async def _get_task_from_block(
        self, db, block_id: UUID, column_type: ColumnTypeEnum
    ) -> Optional[Task]:
        """Obtiene la siguiente tarea de un bloque y columna específica."""
        filter_condition = and_(
            Task.block_id == block_id,
            Task.column_type == column_type,
            Task.status == StatusEnum.active,
        )
        if self.presented_tasks_in_block:
            filter_condition = and_(
                filter_condition,
                ~Task.id.in_(self.presented_tasks_in_block),
            )
        result = await db.execute(
            select(Task).filter(filter_condition).order_by(
                Task.position_in_column,
                Task.created_at,
                Task.id,
            )
        )
        return result.scalars().first()

    async def _get_active_tasks_in_block(self, db, block_id: UUID) -> List[Task]:
        """Devuelve tareas activas de un bloque (no-negociables primero)."""
        result = await db.execute(
            select(Task)
            .filter(and_(Task.block_id == block_id, Task.status == StatusEnum.active))
            .order_by(
                case(
                    (Task.column_type == ColumnTypeEnum.non_negotiable, 0),
                    else_=1,
                ),
                Task.position_in_column,
                Task.created_at,
                Task.id,
            )
        )
        return result.scalars().all()

    def _advance_to_next_block(self) -> None:
        """Avanza al siguiente bloque y reinicia estado de iteración."""
        self.current_block_index += 1
        self.current_block_id = None
        self.current_task_id = None
        self.presented_tasks_in_block.clear()
        self.pending_review_tasks.clear()
        self.worked_in_current_iteration = False

    @staticmethod
    def _task_to_dict(task: Task, block: Block) -> Dict:
        """Convierte una tarea a diccionario."""
        return {
            "id": str(task.id),
            "block_id": str(task.block_id),
            "block_name": block.name,
            "description": task.description,
            "column_type": task.column_type.value,
            "status": task.status.value,
            "position": task.position_in_column,
            "created_at": task.created_at.isoformat(),
            "updated_at": task.updated_at.isoformat(),
        }

    async def check_block_completion(self, block_id: UUID) -> bool:
        """Verifica si un bloque está completado (sin tareas activas)."""
        async with SessionLocal() as db:
            result = await db.execute(
                select(Task).filter(
                    and_(
                        Task.block_id == block_id,
                        Task.status == StatusEnum.active,
                    )
                )
            )
            return len(result.scalars().all()) == 0

    async def get_unpresented_tasks_in_current_block(self) -> List[Dict]:
        """Obtiene las tareas no presentadas del bloque actual."""
        async with SessionLocal() as db:
            await self._load_state(db)
            result = await db.execute(
                select(Block)
                .filter(
                    and_(
                        Block.user_id == self.user_id,
                        Block.is_completed == False,
                    )
                )
                .order_by(Block.created_at)
            )
            blocks = result.scalars().all()

            if not blocks:
                return []

            block = blocks[self.current_block_index % len(blocks)]

            filter_condition = and_(
                Task.block_id == block.id,
                Task.column_type == ColumnTypeEnum.optional,
                Task.status == StatusEnum.active,
            )
            if self.presented_tasks_in_block:
                filter_condition = and_(
                    filter_condition,
                    ~Task.id.in_(self.presented_tasks_in_block),
                )
            result = await db.execute(
                select(Task).filter(filter_condition).order_by(
                    Task.position_in_column,
                    Task.created_at,
                    Task.id,
                )
            )
            tasks = result.scalars().all()
            return [self._task_to_dict(t, block) for t in tasks]

    async def mark_task_worked(self) -> None:
        """Marca que se trabajó en al menos una tarea de la iteración actual."""
        async with SessionLocal() as db:
            state = await self._load_state(db)
            self.worked_in_current_iteration = True
            await self._persist_state(db, state)

    async def clear_review_task(self, task_id: UUID) -> None:
        """Elimina una tarea del conjunto de revisión pendiente."""
        async with SessionLocal() as db:
            state = await self._load_state(db)
            self.pending_review_tasks.discard(task_id)
            if self.current_task_id == task_id:
                self.current_task_id = None
            await self._persist_state(db, state)

    async def mark_optional_worked(self) -> None:
        """Compatibilidad: equivale a marcar tarea trabajada."""
        await self.mark_task_worked()

    async def clear_ignored_task(self, task_id: UUID) -> None:
        """Compatibilidad: equivale a limpiar tarea de revisión."""
        await self.clear_review_task(task_id)

    async def _get_ignored_tasks_details(self, db, block: Block) -> List[Dict]:
        """Compatibilidad: obtiene detalles de tareas pendientes de revisión."""
        if not self.pending_review_tasks:
            return []
        result = await db.execute(
            select(Task)
            .filter(Task.id.in_(self.pending_review_tasks))
            .order_by(Task.position_in_column, Task.created_at, Task.id)
        )
        return [self._task_to_dict(t, block) for t in result.scalars().all()]

    async def ignore_task(self, task_id: UUID) -> None:
        """Registra una tarea como pendiente de revisión."""
        async with SessionLocal() as db:
            state = await self._load_state(db)
            self.pending_review_tasks.add(task_id)
            if self.current_task_id == task_id:
                self.current_task_id = None
            await self._persist_state(db, state)

    async def is_review_needed(self) -> bool:
        """Indica si existen tareas pendientes de revisión."""
        async with SessionLocal() as db:
            await self._load_state(db)
            return len(self.pending_review_tasks) > 0

    async def review_again(self) -> None:
        """Reinicia la iteración del bloque actual para volver a presentar tareas."""
        async with SessionLocal() as db:
            state = await self._load_state(db)
            self.presented_tasks_in_block.clear()
            self.pending_review_tasks.clear()
            self.current_task_id = None
            self.worked_in_current_iteration = False
            await self._persist_state(db, state)

    async def discard_task(self, task_id: UUID) -> Optional[Dict]:
        """Descarta una tarea y marca avance de iteración."""
        async with SessionLocal() as db:
            state = await self._load_state(db)
            result = await db.execute(select(Task).filter(Task.id == task_id))
            task = result.scalar_one_or_none()
            if not task:
                return None

            result = await db.execute(select(Block).filter(Block.id == task.block_id))
            block = result.scalar_one_or_none()
            if not block:
                return None

            task.status = StatusEnum.discarded
            task.discarded_at = datetime.now(timezone.utc)
            task.updated_at = datetime.now(timezone.utc)

            self.pending_review_tasks.discard(task.id)
            if self.current_task_id == task.id:
                self.current_task_id = None
            self.worked_in_current_iteration = True

            await db.commit()
            await db.refresh(task)
            await self._persist_state(db, state)
            return self._task_to_dict(task, block)

    async def complete_task(self, task_id: UUID) -> Optional[Dict]:
        """Completa una tarea y auto-completa su bloque si ya no quedan activas."""
        async with SessionLocal() as db:
            state = await self._load_state(db)
            result = await db.execute(select(Task).filter(Task.id == task_id))
            task = result.scalar_one_or_none()
            if not task:
                return None

            result = await db.execute(select(Block).filter(Block.id == task.block_id))
            block = result.scalar_one_or_none()
            if not block:
                return None

            task.status = StatusEnum.completed
            task.discarded_at = None
            task.updated_at = datetime.now(timezone.utc)
            await db.commit()

            result = await db.execute(
                select(Task).filter(
                    and_(
                        Task.block_id == block.id,
                        Task.status == StatusEnum.active,
                    )
                )
            )
            active_tasks = result.scalars().all()
            if not active_tasks:
                block.is_completed = True
                await db.commit()

            self.pending_review_tasks.discard(task.id)
            if self.current_task_id == task.id:
                self.current_task_id = None
            self.worked_in_current_iteration = True

            await db.refresh(task)
            await self._persist_state(db, state)
            return self._task_to_dict(task, block)

    async def postpone_task(
        self, task_id: UUID, new_block_id: Optional[UUID] = None
    ) -> Optional[Dict]:
        """
        Pospone una tarea moviéndola al final de su columna (posición max+1).
        Si se indica `new_block_id`, la mueve a ese bloque antes de recalcular posición.
        """
        async with SessionLocal() as db:
            state = await self._load_state(db)
            result = await db.execute(select(Task).filter(Task.id == task_id))
            task = result.scalar_one_or_none()
            if not task:
                return None

            original_block_id = task.block_id
            target_block_id = task.block_id if new_block_id is None else new_block_id

            result = await db.execute(select(Block).filter(Block.id == target_block_id))
            target_block = result.scalar_one_or_none()
            if not target_block:
                return None

            result = await db.execute(
                select(func.max(Task.position_in_column)).filter(
                    and_(
                        Task.block_id == target_block_id,
                        Task.column_type == task.column_type,
                        Task.id != task.id,
                    )
                )
            )
            max_position = result.scalar_one()
            task.block_id = target_block_id
            task.position_in_column = 0 if max_position is None else max_position + 1
            task.updated_at = datetime.now(timezone.utc)

            await db.commit()

            if original_block_id != target_block_id:
                result = await db.execute(select(Block).filter(Block.id == original_block_id))
                original_block = result.scalar_one_or_none()
                if original_block:
                    result = await db.execute(
                        select(Task).filter(
                            and_(
                                Task.block_id == original_block_id,
                                Task.status == StatusEnum.active,
                            )
                        )
                    )
                    if len(result.scalars().all()) == 0:
                        original_block.is_completed = True
                        await db.commit()

            self.pending_review_tasks.discard(task.id)
            if self.current_task_id == task.id:
                self.current_task_id = None
            self.worked_in_current_iteration = True

            await db.refresh(task)
            await self._persist_state(db, state)
            return self._task_to_dict(task, target_block)

    async def discard_ignored_tasks(self) -> int:
        """Descarta las tareas pendientes de revisión del bloque actual y limpia el estado."""
        async with SessionLocal() as db:
            state = await self._load_state(db)
            if not self.pending_review_tasks:
                return 0

            result = await db.execute(
                select(Task).filter(Task.id.in_(self.pending_review_tasks))
            )
            tasks = result.scalars().all()
            for task in tasks:
                task.status = StatusEnum.discarded
                task.discarded_at = datetime.now(timezone.utc)
                task.updated_at = datetime.now(timezone.utc)

            affected = len(tasks)
            self.pending_review_tasks.clear()
            self.current_task_id = None
            self.worked_in_current_iteration = True

            await db.commit()
            await self._persist_state(db, state)
            return affected
