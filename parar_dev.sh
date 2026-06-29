#!/bin/bash

# Script para parar todos los servicios de desarrollo
# Uso: ./parar_dev.sh

echo "Parando servicios de desarrollo..."

if [ -f "docker-compose.dev.yml" ]; then
    docker compose -f docker-compose.dev.yml --env-file .env.dev down
    echo "Servicios de desarrollo parados"
else
    echo "No se encontró docker-compose.dev.yml"
fi

echo ""
echo "Para parar TODOS los contenedores en ejecución:"
echo "  docker stop \$(docker ps -q)"
echo ""
echo "Para eliminar también los volúmenes (PERDERÁS LOS DATOS):"
echo "  docker compose -f docker-compose.dev.yml --env-file .env.dev down -v"
docker image prune -f