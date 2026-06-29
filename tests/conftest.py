import pytest
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from db.models import Base
import os


# Create a test-specific engine with NullPool to avoid connection reuse issues
test_engine = create_async_engine(
    os.environ["DATABASE_URL"],
    echo=True,
    poolclass=NullPool  # Don't pool connections to avoid asyncpg event loop issues
)


def pytest_sessionstart(session):
    """Create database tables once before all tests"""
    async def setup():
        async with test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    
    asyncio.run(setup())


def pytest_sessionfinish(session, exitstatus):
    """Cleanup database after all tests"""
    async def cleanup():
        async with test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await test_engine.dispose()
    
    asyncio.run(cleanup())
