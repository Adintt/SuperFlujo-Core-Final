import os
import asyncio
from logging.config import fileConfig
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config
from alembic import context

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
target_metadata = None

try:
    # SOLO importar Base y modelos, NO db.py
    from src.db.models import *
    
    
    target_metadata = Base.metadata
    print(f"Modelos encontrados: {list(Base.metadata.tables.keys())}")
except ImportError as e:
    print(f"Error importando modelos: {e}")
    target_metadata = None


def get_database_url():
    """
    Construir la URL de la base de datos desde variables de entorno
    """
    # Siempre usar DATABASE_URL primero (configurado para contenedores)
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        print(f"Usando DATABASE_URL: {database_url}")
        return database_url
    
    # Fallback: construir URL para conexión interna entre contenedores
    user = os.getenv("POSTGRES_USER", "postgres")
    password = os.getenv("POSTGRES_PASSWORD", "password")
    host = os.getenv("POSTGRES_HOST", "dev-db")
    port = "5432"
    database = os.getenv("POSTGRES_DB", "superflujo_dev")
    
    url = f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{database}"
    print(f"Construyendo URL: postgresql+asyncpg://{user}:***@{host}:{port}/{database}")
    return url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    """Configure and run migrations."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations():
    """Run migrations in async mode."""
    url = get_database_url()
    
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = url
    
    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()