import os
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool
from pathlib import Path
from dotenv import load_dotenv

# Cargar variables de entorno desde .env
env_path = Path(__file__).parent.parent.parent / '.env'
load_dotenv(dotenv_path=env_path)

def get_database_url():
    """Construir DATABASE_URL dinámicamente si no existe"""
    database_url = os.environ.get("DATABASE_URL")
    
    if not database_url:
        # Construir desde variables individuales
        user = os.environ.get("POSTGRES_USER")
        password = os.environ.get("POSTGRES_PASSWORD")
        host = os.environ.get("POSTGRES_HOST", "localhost")
        port = os.environ.get("POSTGRES_PORT", "5432")
        db = os.environ.get("POSTGRES_DB")
        
        if all([user, password, host, db]):
            database_url = f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{db}"
            print(f"DATABASE_URL construida: postgresql+asyncpg://{user}:***@{host}:{port}/{db}")
        else:
            missing = [k for k, v in {
                "POSTGRES_USER": user,
                "POSTGRES_PASSWORD": password,
                "POSTGRES_HOST": host,
                "POSTGRES_DB": db
            }.items() if not v]
            print(f"Variables de entorno faltantes: {missing}")
            print("Variables disponibles:", [key for key in os.environ.keys() if 'POSTGRES' in key or 'DATABASE' in key])
            raise ValueError(f"Variables de entorno faltantes: {missing}")
    else:
        # Ocultar contraseña en el log
        safe_url = database_url.replace(os.environ.get('POSTGRES_PASSWORD', ''), '***')
        print(f"DATABASE_URL encontrada: {safe_url}")
    
    return database_url

# Obtener DATABASE_URL
try:
    DATABASE_URL = get_database_url()
    
    engine = create_async_engine(DATABASE_URL, echo=True, poolclass=NullPool)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
except Exception as e:
    print(f"Error de configuración de base de datos: {e}")
    raise

# Importar y exponer las funciones de acceso a datos
from .db import (
    create_user,
    get_all_users,
    create_block,
    create_task,
    get_task,
    get_block,
    update_task_status,
    change_task_block,
    update_user_settings,
    increment_user_statistics,
)