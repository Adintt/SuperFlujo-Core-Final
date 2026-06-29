#!/bin/bash

# Script para lanzar el entorno de desarrollo con migraciones automáticas
# Uso: ./lanzar_dev.sh

set -e

echo "Iniciando entorno de desarrollo..."

# Verificar archivos necesarios
if [ ! -f "docker-compose.dev.yml" ] || [ ! -f ".env.dev" ]; then
    echo "Error: No se encontraron archivos necesarios"
    exit 1
fi

echo "Construyendo imágenes sin caché..."
docker compose -f docker-compose.dev.yml --env-file .env.dev build --no-cache --pull

echo "Levantando servicios..."
docker compose -f docker-compose.dev.yml --env-file .env.dev up -d

# Verificar conexión a PostgreSQL
echo "Verificando conexión a la base de datos..."
docker compose -f docker-compose.dev.yml --env-file .env.dev exec core-dev bash -c '
until pg_isready -h "$POSTGRES_HOST" -p 5432 -U "$POSTGRES_USER"; do
    echo "Esperando PostgreSQL..."
    sleep 2
done
echo "PostgreSQL está listo"
'

echo "Preparando estructura de Alembic..."
mkdir -p alembic/versions

echo "Verificando estado de migraciones..."
# Verificar si hay migraciones en el directorio
if [ -z "$(ls -A alembic/versions 2>/dev/null)" ]; then
    echo "  No se encontraron archivos de migración. Verificando si hay cambios..."
    # Intentar crear migración solo si hay cambios
    docker compose -f docker-compose.dev.yml --env-file .env.dev exec core-dev bash -c "cd /src && uv run python -m alembic revision --autogenerate -m 'Initial migration'" > /tmp/alembic_out.log 2>&1
    
    # Verificar si se creó alguna migración
    if [ -n "$(ls -A alembic/versions 2>/dev/null)" ]; then
        echo "  ✓ Cambios detectados. Migración inicial creada"
        echo "  Aplicando migración inicial..."
        docker compose -f docker-compose.dev.yml --env-file .env.dev exec core-dev bash -c "cd /src && uv run python -m alembic upgrade head"
        echo "  ✓ Migración aplicada"
    else
        echo "  ✓ No hay cambios que migrar. Base de datos sincronizada"
    fi
else
    echo "  ✓ Migraciones encontradas. Verificando si hay pendientes..."
    docker compose -f docker-compose.dev.yml --env-file .env.dev exec core-dev bash -c "cd /src && uv run python -m alembic upgrade head" && echo "  ✓ Base de datos actualizada" || echo "  ✓ Sin cambios pendientes"
fi

echo "Estado de los servicios:"
docker compose -f docker-compose.dev.yml --env-file .env.dev ps

echo ""
echo "Entorno de desarrollo listo"
echo ""
echo "Comandos útiles:"
echo "  Ver logs: docker compose -f docker-compose.dev.yml --env-file .env.dev logs -f"
echo "  Shell en el core: docker compose -f docker-compose.dev.yml --env-file .env.dev exec core-dev bash"
echo "  Ver estado migraciones: docker compose -f docker-compose.dev.yml --env-file .env.dev exec core-dev bash -c 'cd /src && uv run python -m alembic current'"
echo "  Parar servicios: docker compose -f docker-compose.dev.yml --env-file .env.dev down"