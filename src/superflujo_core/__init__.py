from .superflujo_common import (
    # Tipos de valor
    UserInfo,
    # CRUD básico (compatibilidad con versiones anteriores)
    create_user,
    create_block,
    create_task,
    change_task_status,
    change_task_block,
    update_user_settings,
    increment_user_statistics,
    # Consultas de usuario
    get_user_by_id,
    get_user_by_username,
    get_user_by_username_or_email,
    initialize_new_user,
    # Consultas de bloques
    get_blocks,
    get_block_by_id,
    get_next_available_block,
    mark_block_as_completed,
    check_block_completion,
    # Consultas de tareas
    get_tasks,
    get_block_tasks,
    get_task_by_id,
    get_task_count_in_column,
    update_task_fields,
    delete_task_permanently,
    # Configuración
    get_settings,
    update_settings_for_user,
    # Estadísticas
    get_statistics,
    recalculate_statistics,
    record_task_completed,
    record_task_discarded,
    record_task_reactivated,
    adjust_discarded_count,
)
from .superfocus_engine import SuperFocusEngine
