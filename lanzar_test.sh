#!/bin/bash
set -e
set -o pipefail

echo "Iniciando tests con Docker y PostgreSQL..."

# Verificar que existe .env.test
if [ ! -f .env.test ]; then
    echo "Error: El archivo .env.test no existe."
    exit 1
fi

# Limpiar contenedores existentes
docker compose -f docker-compose.test.yml --env-file .env.test down --volumes --remove-orphans

# Carpeta y archivo de resultados
RESULTS_DIR="test-results"
mkdir -p "$RESULTS_DIR"
find "$RESULTS_DIR" -type f -name "pytest_docker_*.txt" -delete
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
RESULTS_FILE="$RESULTS_DIR/pytest_docker_${TIMESTAMP}.txt"
RAW_LOG_FILE="$RESULTS_DIR/.pytest_docker_raw_${TIMESTAMP}.log"

# Construir y ejecutar tests
docker compose -f docker-compose.test.yml --env-file .env.test up --build --force-recreate --abort-on-container-exit --no-attach test-db 2>&1 | tee "$RAW_LOG_FILE"
TEST_EXIT_CODE=${PIPESTATUS[0]}

# Extraer solo la parte de pytest al archivo final
awk '
    /test session starts/ {capture=1}
    capture {print}
' "$RAW_LOG_FILE" > "$RESULTS_FILE"

# Si no se detectó bloque de pytest, dejar el log completo para diagnóstico
if [ ! -s "$RESULTS_FILE" ]; then
    cp "$RAW_LOG_FILE" "$RESULTS_FILE"
fi

rm -f "$RAW_LOG_FILE"

# Limpiar al final
docker compose -f docker-compose.test.yml --env-file .env.test down --volumes

echo "Resultados guardados en: $RESULTS_FILE"
exit $TEST_EXIT_CODE
