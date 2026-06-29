# SuperFlujo-core

Biblioteca central de SuperFlujo.

Contiene la lógica común del sistema: modelos, acceso a base de datos, motor de flujo y utilidades compartidas por los demás repositorios.

## Sobre este proyecto

Este repositorio forma parte del **Trabajo de Fin de Grado (TFG) de Adán Valles Toral** y es uno de los tres módulos que componen el sistema **SuperFlujo**:

- **`SuperFlujo-core`** (este repositorio): lógica de negocio, modelos y acceso a datos compartidos.
- [`SuperFlujo-htmx`](../SuperFlujo-htmx): frontend servidor con Ludic + Jinja2 + HTMX.
- [`SuperFlujo-React`](../SuperFlujo-React): backend FastAPI + frontend Next.js/React.

`SuperFlujo-htmx` y `SuperFlujo-React` dependen de este paquete como dependencia local editable (`path = "../SuperFlujo-core"` en su `pyproject.toml`). Por ello, **este repositorio debe clonarse obligatoriamente en la misma carpeta raíz (workspace)** que las implementaciones que lo utilicen:

```
<ruta_workspace>/
├── SuperFlujo-core/      <- este repositorio
├── SuperFlujo-htmx/
└── SuperFlujo-React/
```

## Estructura rápida

- `src/superflujo_core/`: código principal del paquete.
- `src/db/`: conexión y modelos de base de datos.
- `alembic/`: migraciones.
- `tests/`: pruebas automáticas.
- `docker-compose-general/`: compose general del proyecto.

## Requisitos

- Linux recomendado.
- Python 3.12.
- `uv` instalado.

Instalación de `uv` (ejemplo):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## Instalación del entorno

1. Entrar en la carpeta del repositorio:

     ```bash
     cd <ruta_workspace>/<repo-core>
     ```

2. Sincronizar dependencias:

     ```bash
     uv sync
     ```

3. (Opcional) regenerar lock si cambió `pyproject.toml`:

     ```bash
     uv lock
     ```

## Variables de entorno

El paquete carga automáticamente un fichero `.env` situado en la raíz de este repositorio (`SuperFlujo-core/.env`), tanto si se ejecuta directamente como si se usa como dependencia desde `SuperFlujo-htmx` o `SuperFlujo-React`.

1. Copiar la plantilla:

    ```bash
    cp .env.example .env
    ```

2. Editar `.env` y completar con los datos de tu PostgreSQL local:

    ```env
    POSTGRES_USER=your_user
    POSTGRES_PASSWORD=your_password
    POSTGRES_DB=your_database
    POSTGRES_PORT=5432
    DATABASE_URL=postgresql+asyncpg://your_user:your_password@localhost:5432/your_database
    ```

> Este `.env` es compartido: si ejecutas `SuperFlujo-htmx` o `SuperFlujo-React` en local (sin Docker), también leerán la configuración de base de datos desde aquí, ya que ambos referencian `SuperFlujo-core` como dependencia local editable.

> Esto aplica solo a la ejecución **local sin Docker**. Para lanzar `SuperFlujo-htmx` o `SuperFlujo-React` con Docker Compose se usa un `.env` y un `docker-compose.yml` independientes, ubicados en [`docker-compose-general/`](docker-compose-general) (ver la sección "Cómo levantar el proyecto con Docker" en el README de cada implementación).

## Comandos útiles de desarrollo

- Ejecutar Python dentro del entorno:

    ```bash
    uv run python <archivo.py>
    ```

- Formatear con Black:

    ```bash
    uv run black <fichero_o_carpeta>
    ```

- Ejecutar tests:

    ```bash
    uv run pytest
    ```

- Añadir dependencia de proyecto:

    ```bash
    uv add <paquete>
    ```

- Añadir dependencia de desarrollo:

    ```bash
    uv add --dev <paquete>
    ```


## VS Code

Seleccionar el intérprete de `.venv` en:

- `Ctrl+Shift+P` → `Python: Select Interpreter` → `<repo-core>/.venv/bin/python`

