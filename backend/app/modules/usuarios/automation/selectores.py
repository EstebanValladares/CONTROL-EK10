"""Selectores DOM (IDs, XPaths y URLs) para automatización de Aryve con Playwright."""

ARYVE_BASE_URL = "https://suite.ekloud.net:1445/Aryve/"
ARYVE_NUEVO_USUARIO_URL = f"{ARYVE_BASE_URL.rstrip('/')}/#/kontrol/usuarios/id?nuevo"
ARYVE_POSICIONES_URL = f"{ARYVE_BASE_URL.rstrip('/')}/#/kontrol/posiciones"
ARYVE_POSICIONES_NUEVO_URL = f"{ARYVE_BASE_URL.rstrip('/')}/#/kontrol/posiciones/id?nuevo"

PATRONES_CLASIFICADORES_OMITIDOS = (
    "OBRAS (DESARROLLOS)",
    "OBRAS",
    "CENTROS DE COSTOS",
    "CENTRO DE COSTO",
)

SELECTORES = {
    # Login
    "login_user_id": "username",
    "login_pass_id": "password",
    "login_submit_id": "btnSubmit",
    # Datos generales
    "nombre": "formControl_Nombre",
    "apellidos": "formControl_Apellidos",
    "clave": "formControl_Clave",
    "correo": "formControl_Email",
    "telefono": "formControl_Telefono",
    "inicio": "formControl_VigenciaInicio",
    "fin": "formControl_VigenciaFin",
    "estatus_activo": "formControl_usuarios_Estatus",
    # Posición y configuración regional
    "caja_posicion": "select2-formControl_Posicion-container",
    "caja_area": "select2-formControl_AreaOrganizacion-container",
    "caja_timezone": "select2-formControl_TimeZone-container",
    "caja_idioma": "select2-formControl_Idioma-container",
    # Niveles, grupos y clasificadores
    "caja_compania": "select2-formControl_Compania-container",
    "caja_nivel": "select2-formControl_Nivel-container",
    "btn_guardar_niveles": "Niveles_saveButtonKey",
    "caja_grupo": "select2-formControl_Grupo-container",
    "btn_guardar_grupos": "Grupos_saveButtonKey",
    "caja_tipo_clasificador": "select2-formControl_TipoClasificador-container",
    "btn_guardar_clasificadores": "Clasificadores_saveButtonKey",
    # Guardar general
    "btn_guardar_usuario": "//button[contains(@aria-label, 'Guardar') or contains(@data-tip, 'Guardar') or contains(@title, 'Guardar') or .//i[contains(@class, 'icon-cloud-upload')]]",
}

SELECTORES_POSICION = {
    "btn_nueva_posicion": "//button[contains(@class, 'btn-nuevo') or contains(@aria-label, 'Agregar') or contains(@title, 'Agregar') or contains(@title, 'Nuevo')]",
    "clave": "formControl_Clave",
    "nombre": "formControl_Nombre",
    "padre": "select2-formControl_Padre-container",
    "categoria": "select2-formControl_Categoria-container",
    "estatus": "formControl_Estatus",
    "btn_guardar": "//button[contains(@aria-label, 'Guardar') or contains(@data-tip, 'Guardar') or contains(@title, 'Guardar') or contains(@class, 'btn-guardar') or .//i[contains(@class, 'icon-cloud-upload')]]",
}
