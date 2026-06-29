#!/bin/bash

# Script para resetear completamente el entorno de desarrollo
# Uso: ./reset_dev.sh

echo "ADVERTENCIA: Esto eliminará TODOS los datos y migraciones"
read -p "¿Estás seguro? (y/N): " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Operación cancelada"
    exit 0
fi

echo "Parando y eliminando contenedores y volúmenes..."
docker compose -f docker-compose.dev.yml --env-file .env.dev down -v

echo "Eliminando migraciones existentes..."
rm -rf alembic/versions/*

echo "Limpiando caché de Docker..."
docker image prune -f
docker builder prune -f

echo "Reset completo terminado"
echo "Ejecuta ./lanzar_dev.sh para reinicializar"