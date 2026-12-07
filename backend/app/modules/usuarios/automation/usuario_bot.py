"""Orquestador Playwright (headless en segundo plano) para alta de usuarios en Aryve."""
import asyncio
import re
from datetime import datetime
from typing import Any, Awaitable, Callable
from playwright.async_api import Page, async_playwright

from app.core.aryve_client import get_aryve_credentials
from app.core.firebase_client import FirebaseClient, sanitizar_doc_id
from app.modules.usuarios.automation.aryve_http import inferir_area_por_puesto
from app.modules.usuarios.automation.selectores import (
    ARYVE_NUEVO_USUARIO_URL,
    PATRONES_CLASIFICADORES_OMITIDOS,
    SELECTORES,
)
from app.modules.usuarios.automation.ui_helpers import (
    abrir_panel,
    cancelar_y_cerrar_panel,
    click_guardar_aryve,
    guardar_y_cerrar_panel,
    iniciar_sesion_aryve,
    leer_contador_panel,
    marcar_clasificadores_hijos_lote,
    seleccionar_opcion_select2,
    seleccionar_posicion_disponible,
)

# Semáforo global: 1 navegador Playwright a la vez (ideal para VM e2-micro de 1 GB RAM)
_PLAYWRIGHT_SEMAPHORE = asyncio.Semaphore(1)

ProgressCallback = Callable[[int, str], Awaitable[None]]


def _es_puesto_comisionable_ventas(puesto_nombre: str) -> bool:
    p = (puesto_nombre or "").strip().upper()
    return any(clave in p for clave in ("ASESOR DE VENT", "LIDER DE VENT", "GERENTE DE VENT"))


def _extraer_padres_e_hijos(clasificadores: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Desenrolla clasificadores anidados (abuelo -> padre -> hijos) y unifica padres repetidos."""
    acumulado: dict[str, list[str]] = {}
    orden: list[str] = []

    def _recorrer(nodo: Any) -> None:
        if not isinstance(nodo, dict):
            return
        for k, v in nodo.items():
            clave_padre = str(k or "").strip()
            if not clave_padre or _es_clasificador_omitido(clave_padre):
                continue
            if isinstance(v, dict):
                _recorrer(v)
            elif isinstance(v, list):
                limpios = [str(x).strip() for x in v if str(x).strip()]
                if limpios:
                    if clave_padre not in acumulado:
                        acumulado[clave_padre] = []
                        orden.append(clave_padre)
                    for item in limpios:
                        if item not in acumulado[clave_padre]:
                            acumulado[clave_padre].append(item)
            elif v:
                val_str = str(v).strip()
                if val_str:
                    if clave_padre not in acumulado:
                        acumulado[clave_padre] = []
                        orden.append(clave_padre)
                    if val_str not in acumulado[clave_padre]:
                        acumulado[clave_padre].append(val_str)

    _recorrer(clasificadores)
    return [(p, acumulado[p]) for p in orden]


_PLANTILLA_PUESTO_CACHE: dict[str, dict[str, Any]] = {}


_FALLBACK_FAMILIA_PUESTO: tuple[tuple[str, str], ...] = (
    ("ASESOR DE VENT", "ASESOR DE VENTA"),
    ("BROKER", "BROKER QUERETARO"),
    ("ASESOR CALL CENTER", "ASESOR CALL CENTER QUERETARO"),
    ("LIDER CALL CENTER", "LIDER CALL CENTER TAMPICO"),
    ("LIDER DE VENT", "LIDER DE VENTAS TAMPICO"),
    ("GERENTE DE VENT", "GERENTE DE VENTAS TAMPICO"),
    ("RESIDENTE DE OBRA", "RESIDENTE DE OBRA TAMPICO"),
    ("AUXILIAR DE OBRA", "AUXILIAR DE OBRA"),
    ("CONTRALOR DE OBRA", "CONTRALOR DE OBRA"),
    ("ANALISTA DE TITULACION", "ANALISTA DE TITULACION TAMPICO"),
)


async def _cargar_plantilla_puesto(puesto_nombre: str, forzar: bool = False) -> dict[str, Any]:
    """Lee la plantilla del puesto (Área, Niveles, Grupos, Clasificadores) con caché y herencia por familia."""
    nombre_upper = (puesto_nombre or "").strip().upper()
    if not nombre_upper:
        return {}
    if not forzar and nombre_upper in _PLANTILLA_PUESTO_CACHE:
        return _PLANTILLA_PUESTO_CACHE[nombre_upper]

    def _fetch() -> dict[str, Any]:
        try:
            db = FirebaseClient.get_db()
            if db is None:
                return {}
            col = db.collection("POSICIONES")
            snap = col.document(sanitizar_doc_id(nombre_upper)).get(timeout=8.0)
            datos = (snap.to_dict() or {}) if snap.exists else {}

            # Si es una posición recién creada sin plantilla (sin niveles/grupos/área), heredar de su familia base
            tiene_plantilla = bool(
                datos.get("niveles_asignados") or datos.get("grupos") or datos.get("clasificadores")
            )
            if not tiene_plantilla:
                for patron, doc_base in _FALLBACK_FAMILIA_PUESTO:
                    if patron in nombre_upper and doc_base != nombre_upper:
                        snap_base = col.document(sanitizar_doc_id(doc_base)).get(timeout=6.0)
                        if snap_base.exists:
                            base_dict = snap_base.to_dict() or {}
                            datos = {**base_dict, **{k: v for k, v in datos.items() if v}}
                        break
            return datos
        except Exception as exc:
            print(f"[UsuarioBot] Aviso leyendo plantilla de Firestore (posible 429): {exc}")
            return {}

    res = await asyncio.to_thread(_fetch)
    if not res.get("area_organizacion") and not res.get("area_clave"):
        cve_inf, nom_inf = inferir_area_por_puesto(nombre_upper)
        if cve_inf:
            res = {**res, "area_clave": cve_inf, "area_organizacion": nom_inf}
    if res:
        _PLANTILLA_PUESTO_CACHE[nombre_upper] = res
    return res


def _es_clasificador_omitido(nombre_padre: str) -> bool:
    texto = str(nombre_padre or "").strip().upper()
    return any(pat in texto for pat in PATRONES_CLASIFICADORES_OMITIDOS)


async def _configurar_agente_comisionable(page: Page, id_aryve: str) -> None:
    """Para puestos de Ventas: sobre el usuario ya guardado (#id_aryve), activa COMISIONABLE en Información de Agente."""
    uid = str(id_aryve or "").strip()
    if not uid:
        return
    try:
        url_usr = f"https://suite.ekloud.net:1445/Aryve/#/kontrol/usuarios/{uid}"
        if f"/usuarios/{uid}" not in page.url or "/agentes/" in page.url:
            await page.goto(url_usr, wait_until="domcontentloaded", timeout=60_000)

        btn_agente = page.locator(
            "xpath=//button[@aria-label='Información de Agente' or contains(.,'Información de Agente') or contains(@title,'Información de Agente')]"
        ).first
        await btn_agente.wait_for(state="visible", timeout=30_000)
        await btn_agente.click(timeout=10_000, no_wait_after=True)
        await page.wait_for_url(f"**/agentes/{uid}**", timeout=30_000)
        await asyncio.sleep(0.8)

        btn_editar = page.locator(
            "xpath=//button[contains(@class,'btn-editar') or contains(@title,'Editar')]"
        ).first
        await btn_editar.wait_for(state="visible", timeout=25_000)
        await btn_editar.click(timeout=10_000, no_wait_after=True)
        await asyncio.sleep(0.8)

        chk = page.locator(
            "xpath=//input[@type='checkbox' and (contains(translate(@id,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'comisionable') or contains(translate(@name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'comisionable'))]"
        ).first
        if await chk.count() == 0:
            chk_clicked = await page.evaluate(
                """() => {
                    const els = document.querySelectorAll('label, span, div, td');
                    for (const el of els) {
                        if ((el.innerText || '').trim().toUpperCase() === 'COMISIONABLE') {
                            let p = el.parentElement;
                            for (let d = 0; d < 4 && p; d++) {
                                const c = p.querySelector('input[type="checkbox"]');
                                if (c) {
                                    if (!c.checked) c.click();
                                    return true;
                                }
                                p = p.parentElement;
                            }
                        }
                    }
                    return false;
                }"""
            )
            print("[UsuarioBot] COMISIONABLE via texto:", chk_clicked)
        elif not await chk.is_checked():
            try:
                await chk.click(timeout=4_000)
            except Exception:
                await chk.evaluate("el => el.click()")

        await asyncio.sleep(0.4)
        await click_guardar_aryve(page)
        try:
            await btn_editar.wait_for(state="visible", timeout=20_000)
        except Exception:
            await asyncio.sleep(1.5)
    except Exception as exc:
        print(f"[UsuarioBot] Aviso en _configurar_agente_comisionable(#{uid}): {exc}")


async def _asignar_niveles(page: Page, compania: str, nivel: str) -> None:
    if not await abrir_panel(page, "NIVELES ASIGNADOS"):
        return
    ok_c = await seleccionar_opcion_select2(page, SELECTORES["caja_compania"], compania)
    ok_n = await seleccionar_opcion_select2(page, SELECTORES["caja_nivel"], nivel)
    if ok_c and ok_n:
        await guardar_y_cerrar_panel(page, "NIVELES ASIGNADOS", SELECTORES["btn_guardar_niveles"])
    else:
        await cancelar_y_cerrar_panel(page, "NIVELES ASIGNADOS")


async def _asignar_grupos(page: Page, grupo: str) -> None:
    if not await abrir_panel(page, "GRUPOS"):
        return
    if await seleccionar_opcion_select2(page, SELECTORES["caja_grupo"], grupo):
        await guardar_y_cerrar_panel(page, "GRUPOS", SELECTORES["btn_guardar_grupos"])
    else:
        await cancelar_y_cerrar_panel(page, "GRUPOS")


async def _asignar_clasificadores(
    page: Page,
    clasificadores: dict[str, Any],
    on_progress: ProgressCallback | None = None,
    base_pct: int = 55,
    span_pct: int = 35,
) -> int:
    if not isinstance(clasificadores, dict):
        return 0
    pares = _extraer_padres_e_hijos(clasificadores)
    if not pares:
        return 0

    total_bloques = len(pares)
    total_marcados = 0
    for idx, (nombre_padre, hijos) in enumerate(pares, start=1):
        if _es_clasificador_omitido(nombre_padre):
            continue
        if on_progress is not None:
            pct = base_pct + int((idx - 1) / max(total_bloques, 1) * span_pct)
            await on_progress(pct, f"Clasificadores ({idx}/{total_bloques}): {nombre_padre}...")

        # Auto-recuperación: si en edición de usuario existente Aryve salió de Edición, reactivarlo
        if "/usuarios/id" not in page.url:
            btn_ed = page.locator("xpath=//button[contains(@class,'btn-editar') or contains(@title,'Editar')]").first
            if await btn_ed.is_visible():
                try:
                    await btn_ed.click(timeout=3_000)
                except Exception:
                    try:
                        await btn_ed.evaluate("el => el.click()", timeout=2_000)
                    except Exception:
                        pass
                await asyncio.sleep(1.0)

        if not await abrir_panel(page, "CLASIFICADORES"):
            continue
        ok_tipo = await seleccionar_opcion_select2(
            page, SELECTORES["caja_tipo_clasificador"], nombre_padre
        )
        if not ok_tipo:
            await cancelar_y_cerrar_panel(page, "CLASIFICADORES")
            continue

        marcados = await marcar_clasificadores_hijos_lote(page, hijos)
        if marcados > 0:
            total_marcados += marcados
            await guardar_y_cerrar_panel(
                page, "CLASIFICADORES", SELECTORES["btn_guardar_clasificadores"]
            )
        else:
            # Si ninguno existe ya en Aryve (o ya estaban asignados), cerrar panel sin esperar timeout
            await cancelar_y_cerrar_panel(page, "CLASIFICADORES")
    return total_marcados


async def llenar_y_guardar_usuario(
    page: Page,
    datos: dict[str, Any],
    puesto_cfg: dict[str, Any],
    on_progress: ProgressCallback,
) -> dict[str, Any]:
    """Llena y guarda un usuario en una sesión Playwright ya autenticada."""
    nombres = str(datos.get("nombres") or "").strip().upper()
    apellidos = str(datos.get("apellidos") or "").strip().upper()
    correo_clave = str(datos.get("correo_clave") or "").strip().lower()
    puesto_nom = str(datos.get("posicion") or "").strip().upper()
    guardar_prod = bool(datos.get("guardar_produccion", True))

    await on_progress(58, "Abriendo formulario de nuevo usuario...")
    await page.goto(ARYVE_NUEVO_USUARIO_URL, wait_until="domcontentloaded", timeout=60_000)
    await page.locator(f"#{SELECTORES['nombre']}").wait_for(state="visible", timeout=60_000)

    await on_progress(66, "Llenando datos generales y posición...")
    clave_usuario = correo_clave
    email_usuario = correo_clave if "@" in correo_clave else f"{correo_clave}@grupovelas.com"
    telefono_usuario = str(datos.get("telefono") or puesto_cfg.get("telefono") or "8100000000").strip()
    hoy_str = datetime.now().strftime("%d/%m/%Y")
    fin_str = "31/12/2099"

    await page.fill(f"#{SELECTORES['nombre']}", nombres)
    await page.keyboard.press("Tab")
    await page.fill(f"#{SELECTORES['apellidos']}", apellidos)
    await page.keyboard.press("Tab")
    await page.fill(f"#{SELECTORES['clave']}", clave_usuario)
    await page.keyboard.press("Tab")
    await page.fill(f"#{SELECTORES['correo']}", email_usuario)
    await page.keyboard.press("Tab")
    await page.fill(f"#{SELECTORES['telefono']}", telefono_usuario)
    await page.keyboard.press("Tab")

    for date_id, date_val in [(SELECTORES["inicio"], hoy_str), (SELECTORES["fin"], fin_str)]:
        inp_date = page.locator(f"#{date_id}")
        await inp_date.click(timeout=4_000)
        await asyncio.sleep(0.2)
        await page.keyboard.press("Control+A")
        await page.keyboard.type(date_val, delay=20)
        await page.keyboard.press("Enter")
        await page.keyboard.press("Tab")
        await asyncio.sleep(0.2)

    chk = page.locator(f"#{SELECTORES['estatus_activo']}")
    if await chk.count() > 0 and not await chk.is_checked():
        lbl_est = page.locator(f"label[for='{SELECTORES['estatus_activo']}']").first
        if await lbl_est.count() > 0:
            await lbl_est.click()

    if puesto_nom:
        await seleccionar_posicion_disponible(page, SELECTORES["caja_posicion"], puesto_nom)

    area_org = str(puesto_cfg.get("area_organizacion") or puesto_cfg.get("area") or "").strip()
    if area_org:
        await seleccionar_opcion_select2(page, SELECTORES["caja_area"], area_org)

    tz = str(puesto_cfg.get("time_zone") or "Guadalajara, Ciudad de México, Monterrey")
    await seleccionar_opcion_select2(page, SELECTORES["caja_timezone"], tz)
    await asyncio.sleep(0.4)

    await on_progress(80, "Asignando niveles y grupos...")
    for n in puesto_cfg.get("niveles_asignados") or []:
        if isinstance(n, dict) and n.get("compania") and n.get("nivel"):
            await _asignar_niveles(page, n["compania"], n["nivel"])

    grupos_lista = [str(g).strip() for g in (puesto_cfg.get("grupos") or []) if str(g).strip()]
    for g in grupos_lista:
        await _asignar_grupos(page, g)
    if grupos_lista and await leer_contador_panel(page, "GRUPOS") == 0:
        await asyncio.sleep(0.5)
        for g in grupos_lista:
            await _asignar_grupos(page, g)

    clasificadores = puesto_cfg.get("clasificadores") or {}
    if clasificadores:
        await on_progress(84, "Asignando clasificadores del puesto...")
        marcados_alta = await _asignar_clasificadores(
            page, clasificadores, on_progress=on_progress, base_pct=84, span_pct=9
        )
        if marcados_alta == 0 and await leer_contador_panel(page, "CLASIFICADORES") == 0:
            await asyncio.sleep(0.5)
            await _asignar_clasificadores(
                page, clasificadores, on_progress=on_progress, base_pct=88, span_pct=5
            )

    for sec_pendiente in ("NIVELES ASIGNADOS", "GRUPOS", "CLASIFICADORES"):
        await cancelar_y_cerrar_panel(page, sec_pendiente)

    url_final = page.url
    id_aryve_creado = ""
    if guardar_prod:
        await on_progress(94, "Guardando usuario en Aryve...")
        await click_guardar_aryve(page)
        for _ in range(60):
            await asyncio.sleep(0.5)
            url_final = page.url
            m_id = re.search(r"(?:[?&]id=|/usuarios/)(\d+)", url_final)
            if m_id:
                id_aryve_creado = m_id.group(1)
                break
        await asyncio.sleep(1.0)

        if id_aryve_creado and _es_puesto_comisionable_ventas(puesto_nom):
            await on_progress(98, "Activando agente comisionable...")
            await _configurar_agente_comisionable(page, id_aryve_creado)
            url_final = f"https://suite.ekloud.net:1445/Aryve/#/kontrol/usuarios/{id_aryve_creado}"

    return {
        "id_aryve": id_aryve_creado,
        "clave": clave_usuario,
        "nombres": nombres,
        "apellidos": apellidos,
        "correo_clave": email_usuario,
        "posicion": puesto_nom,
        "area": area_org,
        "telefono": telefono_usuario,
        "vigencia_fin": fin_str,
        "url_final": url_final,
    }


async def ejecutar_alta_usuario_playwright(
    datos: dict[str, Any],
    on_progress: ProgressCallback,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    """Ejecuta el alta completa de usuario en Aryve en segundo plano (Playwright headless)."""
    if not aryve_user or not aryve_pass:
        aryve_user, aryve_pass = get_aryve_credentials()
    if not aryve_user or not aryve_pass:
        raise RuntimeError("Faltan credenciales de Aryve (configúralas en tu perfil o en .env).")

    puesto_nom = str(datos.get("posicion") or "").strip().upper()
    puesto_cfg = await _cargar_plantilla_puesto(puesto_nom)

    async with _PLAYWRIGHT_SEMAPHORE:
        await on_progress(10, "Iniciando navegador Playwright (segundo plano)...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=["--disable-dev-shm-usage", "--no-sandbox", "--disable-gpu"],
            )
            context = await browser.new_context(
                ignore_https_errors=True,
                viewport={"width": 1440, "height": 900},
            )
            page = await context.new_page()

            try:
                await on_progress(25, "Iniciando sesión en Aryve...")
                await iniciar_sesion_aryve(page, aryve_user, aryve_pass)
                return await llenar_y_guardar_usuario(page, datos, puesto_cfg, on_progress)
            finally:
                await context.close()
                await browser.close()


async def ejecutar_alta_completa_playwright(
    pos_datos: dict[str, Any],
    usr_datos: dict[str, Any],
    on_progress: ProgressCallback,
    on_posicion_done: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    """Crea Posición y Usuario en Aryve reutilizando 1 solo navegador y 1 solo login."""
    from app.modules.usuarios.automation.posicion_bot import llenar_y_guardar_posicion

    if not aryve_user or not aryve_pass:
        aryve_user, aryve_pass = get_aryve_credentials()
    if not aryve_user or not aryve_pass:
        raise RuntimeError("Faltan credenciales de Aryve (configúralas en tu perfil o en .env).")

    puesto_nom = str(usr_datos.get("posicion") or pos_datos.get("nombre") or "").strip().upper()
    usr_datos = {**usr_datos, "posicion": puesto_nom}
    puesto_cfg = await _cargar_plantilla_puesto(puesto_nom)

    async with _PLAYWRIGHT_SEMAPHORE:
        await on_progress(10, "Iniciando navegador Playwright (sesión única)...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=["--disable-dev-shm-usage", "--no-sandbox", "--disable-gpu"],
            )
            context = await browser.new_context(
                ignore_https_errors=True,
                viewport={"width": 1440, "height": 900},
            )
            page = await context.new_page()

            try:
                await on_progress(18, "Iniciando sesión única en Aryve...")
                await iniciar_sesion_aryve(page, aryve_user, aryve_pass)

                pos_res = await llenar_y_guardar_posicion(page, pos_datos, on_progress)
                if on_posicion_done is not None:
                    await on_posicion_done(pos_res)

                usr_res = await llenar_y_guardar_usuario(page, usr_datos, puesto_cfg, on_progress)
                return {"posicion": pos_res, "usuario": usr_res}
            finally:
                await context.close()
                await browser.close()


async def ejecutar_asignacion_clasificadores_playwright(
    id_aryve: str,
    puesto: str,
    on_progress: ProgressCallback,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    """Abre el perfil del usuario existente (#id_aryve), entra en Edición y asigna clasificadores."""
    if not aryve_user or not aryve_pass:
        aryve_user, aryve_pass = get_aryve_credentials()
    if not aryve_user or not aryve_pass:
        raise RuntimeError("Faltan credenciales de Aryve (configúralas en tu perfil o en .env).")

    uid_clean = str(id_aryve or "").strip()
    puesto_nom = str(puesto or "").strip().upper()
    if not uid_clean or uid_clean in ("0", "None", "N/D"):
        raise RuntimeError("El usuario seleccionado no tiene un ID de Aryve válido.")

    puesto_cfg = await _cargar_plantilla_puesto(puesto_nom)
    clasificadores = puesto_cfg.get("clasificadores") or {}
    if not isinstance(clasificadores, dict) or not clasificadores:
        raise RuntimeError(f"El puesto '{puesto_nom}' no tiene clasificadores configurados en Firestore.")

    url_perfil = f"https://suite.ekloud.net:1445/Aryve/#/kontrol/usuarios/{uid_clean}"

    async with _PLAYWRIGHT_SEMAPHORE:
        await on_progress(10, "Iniciando navegador Playwright...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=["--disable-dev-shm-usage", "--no-sandbox", "--disable-gpu"],
            )
            context = await browser.new_context(
                ignore_https_errors=True,
                viewport={"width": 1440, "height": 900},
            )
            page = await context.new_page()

            try:
                await on_progress(25, "Iniciando sesión en Aryve...")
                await iniciar_sesion_aryve(page, aryve_user, aryve_pass)

                await on_progress(40, f"Abriendo perfil #{uid_clean}...")
                await page.goto(url_perfil, wait_until="domcontentloaded", timeout=60_000)
                await asyncio.sleep(1.5)
                if f"/usuarios/{uid_clean}" not in page.url:
                    await page.goto(url_perfil, wait_until="domcontentloaded", timeout=60_000)

                btn_editar = page.locator(
                    "xpath=//button[contains(@class,'btn-editar') or contains(@title,'Editar')]"
                ).first
                await btn_editar.wait_for(state="visible", timeout=45_000)
                try:
                    await page.locator(
                        "xpath=//div[contains(@class,'panel-heading') and contains(translate(.,'abcdefghijklmnopqrstuvwxyz','ABCDEFGHIJKLMNOPQRSTUVWXYZ'),'CLASIFICADORES')]"
                    ).first.wait_for(state="visible", timeout=20_000)
                except Exception:
                    pass
                await asyncio.sleep(1.5)

                # Entrar en modo edición con reintento seguro
                en_edicion = False
                for _ in range(5):
                    if await page.locator("button.btn-editing, #formControl_Nombre").first.is_visible():
                        await asyncio.sleep(1.0)
                        if await page.locator("button.btn-editing, #formControl_Nombre").first.is_visible():
                            en_edicion = True
                            break
                    if await btn_editar.is_visible():
                        try:
                            await btn_editar.click(timeout=4_000)
                        except Exception:
                            try:
                                await btn_editar.evaluate("el => el.click()", timeout=2_000)
                            except Exception:
                                pass
                    try:
                        await page.locator("button.btn-editing, #formControl_Nombre").first.wait_for(
                            state="visible", timeout=6_000
                        )
                    except Exception:
                        await asyncio.sleep(1.0)

                if not en_edicion:
                    raise RuntimeError(f"No se pudo activar el modo Edición en el perfil #{uid_clean}.")
                await asyncio.sleep(0.8)

                await on_progress(52, "Asignando clasificadores del puesto...")
                marcados = await _asignar_clasificadores(
                    page, clasificadores, on_progress=on_progress, base_pct=52, span_pct=36
                )

                contador_panel = await leer_contador_panel(page, "CLASIFICADORES")
                if marcados == 0 and contador_panel > 0:
                    return {
                        "id_aryve": uid_clean,
                        "puesto": puesto_nom,
                        "clasificadores_asignados": contador_panel,
                    }
                if contador_panel == 0 and marcados == 0:
                    raise RuntimeError(
                        f"Ninguno de los clasificadores del puesto existe disponible en Aryve para #{uid_clean}."
                    )

                await on_progress(92, f"Guardando {contador_panel} clasificadores en Aryve...")
                await click_guardar_aryve(page)

                # Esperar confirmación real de guardado (regreso a modo vista con btn-editar visible)
                try:
                    await btn_editar.wait_for(state="visible", timeout=30_000)
                except Exception:
                    await asyncio.sleep(4.0)
                await asyncio.sleep(1.5)

                contador_final = await leer_contador_panel(page, "CLASIFICADORES")
                if contador_final == 0:
                    raise RuntimeError(
                        f"Aryve no persistió los clasificadores al guardar el perfil #{uid_clean}."
                    )

                return {
                    "id_aryve": uid_clean,
                    "puesto": puesto_nom,
                    "clasificadores_asignados": contador_final,
                }
            finally:
                await context.close()
                await browser.close()
