import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, DateTime, Boolean, Integer, ForeignKey, Enum, Text, UniqueConstraint, JSON
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import relationship, declarative_base
Base = declarative_base()

class ColumnTypeEnum(enum.Enum):
    optional = "optional"
    non_negotiable = "non_negotiable"

class StatusEnum(enum.Enum):
    active = "active"
    completed = "completed"
    discarded = "discarded"

class User(Base):
    __tablename__ = "users"
    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username = Column(String, unique=True, nullable=False)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    settings = relationship("UserSettings", back_populates="user", uselist=False)
    statistics = relationship("UserStatistics", back_populates="user", uselist=False)
    superfocus_state = relationship("SuperFocusState", back_populates="user", uselist=False)
    blocks = relationship("Block", back_populates="user")

class UserSettings(Base):
    __tablename__ = "user_settings"
    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"), unique=True, nullable=False)
    show_completed_blocks = Column(Boolean, default=False, nullable=False)
    delete_completed_blocks = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    user = relationship("User", back_populates="settings")

class Block(Base):
    __tablename__ = "blocks"
    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    name = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    is_completed = Column(Boolean, default=False, nullable=False)
    user = relationship("User", back_populates="blocks")
    tasks = relationship("Task", back_populates="block")

class Task(Base):
    __tablename__ = "tasks"
    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    block_id = Column(PG_UUID(as_uuid=True), ForeignKey("blocks.id"), nullable=False)
    description = Column(Text, nullable=False)
    column_type = Column(Enum(ColumnTypeEnum), nullable=False)
    status = Column(Enum(StatusEnum), nullable=False)
    position_in_column = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    discarded_at = Column(DateTime(timezone=True), nullable=True)
    block = relationship("Block", back_populates="tasks")

class UserStatistics(Base):
    __tablename__ = "user_statistics"
    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"), unique=True, nullable=False)
    tasks_completed = Column(Integer, default=0, nullable=False)
    tasks_discarded = Column(Integer, default=0, nullable=False)
    tasks_reactivated = Column(Integer, default=0, nullable=False)
    user = relationship("User", back_populates="statistics")


class SuperFocusState(Base):
    __tablename__ = "superfocus_states"
    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"), unique=True, nullable=False)
    current_block_index = Column(Integer, default=0, nullable=False)
    current_block_id = Column(PG_UUID(as_uuid=True), ForeignKey("blocks.id"), nullable=True)
    current_task_id = Column(PG_UUID(as_uuid=True), ForeignKey("tasks.id"), nullable=True)
    presented_task_ids = Column(JSON, default=list, nullable=False)
    pending_review_task_ids = Column(JSON, default=list, nullable=False)
    worked_in_current_iteration = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    user = relationship("User", back_populates="superfocus_state")