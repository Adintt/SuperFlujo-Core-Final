#!/bin/bash
set -e

echo "Esperando que la base de datos esté disponible..."
until pg_isready -h $POSTGRES_HOST -p $POSTGRES_PORT -U $POSTGRES_USER; do
  echo "PostgreSQL no está listo - esperando..."
  sleep 2
done
echo "PostgreSQL está listo"

# Asegurar que las dependencias están instaladas (necesario cuando se monta el volumen)
echo "Verificando dependencias..."
uv sync --group dev

if [ -f "alembic.ini" ] && [ -d "alembic/versions" ]; then
  echo "Ejecutando migraciones..."
  uv run python -m alembic upgrade head
  echo "Migraciones completadas"
else
  echo "No se encontraron configuraciones de Alembic"
fi

echo "Contenedor listo para desarrollo"
exec "$@"
