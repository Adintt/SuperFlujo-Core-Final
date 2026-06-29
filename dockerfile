FROM python:3.12-slim

WORKDIR /src

# Instalar dependencias del sistema para PostgreSQL
RUN apt-get update && apt-get install -y \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Instalar uv
RUN pip install uv

# Copiar TODO el código primero
COPY . .

# Ahora sincronizar las dependencias
RUN uv lock
RUN uv sync --group dev

CMD ["uv", "run", "pytest", "./tests/", "-v"]