"""Orquestador Playwright (headless en segundo plano) para alta de usuarios en Aryve."""
import asyncio
import re
from datetime import datetime
from typing import Any, Awaitable, Callable
from playwright.async_api import Page, async_playwright

from app.core.aryve_client import get_aryve_credentials
from app.core.firebase_client import FirebaseClient, sanitizar_doc_id
from app.modules.usuarios.automation.selectores import (
    ARYVE_NUEVO_USUARIO_URL,
    PATRONES_CLASIFICADORES_OMITIDOS,
    SELECTORES,
)
from app.modules.usuarios.automation.ui_helpers import (
    abrir_panel,
    buscar_y_marcar_clasificador_hijo,
    cancelar_y_cerrar_panel,
    click_guardar_aryve,
    guardar_y_cerrar_panel,
    iniciar_sesion_aryve,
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
    """Desenrolla clasificadores anidados (abuelo -> padre -> hijos) en pares (padre, hijos)."""
    pares: list[tuple[str, list[str]]] = []
    for k, v in clasificadores.items():
        if _es_clasificador_omitido(k):
            continue
        if isinstance(v, dict):
            pares.extend(_extraer_padres_e_hijos(v))
        elif isinstance(v, list):
            limpios = [str(x).strip() for x in v if str(x).strip()]
            if limpios:
                pares.append((str(k).strip(), limpios))
        elif v:
            pares.append((str(k).strip(), [str(v).strip()]))
    return pares


_PLANTILLA_PUESTO_CACHE: dict[str, dict[str, Any]] = {}


async def _cargar_plantilla_puesto(puesto_nombre: str, forzar: bool = False) -> dict[str, Any]:
    """Lee la plantilla del puesto (Área, Niveles, Grupos, Clasificadores) con caché en memoria."""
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
            snap = db.collection("POSICIONES").document(sanitizar_doc_id(nombre_upper)).get(timeout=8.0)
            return (snap.to_dict() or {}) if snap.exists else {}
        except Exception as exc:
            print(f"[UsuarioBot] Aviso leyendo plantilla de Firestore (posible 429): {exc}")
            return {}

    res = await asyncio.to_thread(_fetch)
    if res:
        _PLANTILLA_PUESTO_CACHE[nombre_upper] = res
    return res


def _es_clasificador_omitido(nombre_padre: str) -> bool:
    texto = str(nombre_padre or "").strip().upper()
    return any(pat in texto for pat in PATRONES_CLASIFICADORES_OMITIDOS)


async def _configurar_agente_comisionable(page: Page) -> None:
    """Para puestos de Ventas: activa COMISIONABLE en Información de Agente y regresa con btn-cancelar."""
    try:
        btn_agente = page.locator(
            "xpath=//button[@aria-label='Información de Agente' or contains(.,'Información de Agente') or contains(@title,'Información de Agente')]"
        ).first
        await btn_agente.click(timeout=10_000)
        await page.wait_for_url("**/agentes**", timeout=20_000)
        await asyncio.sleep(0.6)

        btn_editar = page.locator(
            "xpath=//button[contains(@class,'btn-editar') or contains(@title,'Editar')]"
        ).first
        await btn_editar.click(timeout=12_000)
        await asyncio.sleep(0.5)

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

        await asyncio.sleep(0.3)
        await click_guardar_aryve(page)
        try:
            await page.locator("xpath=//button[contains(@class,'btn-editar') or contains(@title,'Editar')]").first.wait_for(
                state="visible", timeout=15_000
            )
        except Exception:
            await asyncio.sleep(1.5)

        btn_regresar = page.locator(
            "xpath=//button[contains(@class,'btn-cancelar') and (@aria-label='Regresar' or @data-tip='Regresar' or @title='Regresar')] | //button[contains(@class,'btn-cancelar')]"
        ).first
        if await btn_regresar.count() > 0:
            await btn_regresar.scroll_into_view_if_needed(timeout=4_000)
            try:
                await btn_regresar.click(timeout=6_000)
            except Exception:
                await btn_regresar.evaluate("el => el.click()")
            await page.wait_for_url("**/usuarios/id**", timeout=20_000)
            await page.locator(f"#{SELECTORES['nombre']}").wait_for(state="visible", timeout=20_000)
            return

        if "/usuarios/id" not in page.url:
            await page.goto(ARYVE_NUEVO_USUARIO_URL, wait_until="domcontentloaded", timeout=30_000)
            await page.locator(f"#{SELECTORES['nombre']}").wait_for(state="visible", timeout=20_000)
    except Exception as exc:
        print(f"[UsuarioBot] Aviso en _configurar_agente_comisionable: {exc}")
        if "/usuarios/id" not in page.url:
            await page.goto(ARYVE_NUEVO_USUARIO_URL, wait_until="domcontentloaded", timeout=30_000)
            await page.locator(f"#{SELECTORES['nombre']}").wait_for(state="visible", timeout=20_000)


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


async def _asignar_clasificadores(page: Page, clasificadores: dict[str, Any]) -> None:
    if not isinstance(clasificadores, dict):
        return
    pares = _extraer_padres_e_hijos(clasificadores)
    for nombre_padre, hijos in pares:
        if _es_clasificador_omitido(nombre_padre):
            continue
        if not await abrir_panel(page, "CLASIFICADORES"):
            continue
        ok_tipo = await seleccionar_opcion_select2(
            page, SELECTORES["caja_tipo_clasificador"], nombre_padre
        )
        if not ok_tipo:
            await cancelar_y_cerrar_panel(page, "CLASIFICADORES")
            continue

        await asyncio.sleep(0.4)
        for h in hijos:
            await buscar_y_marcar_clasificador_hijo(page, h)

        await guardar_y_cerrar_panel(
            page, "CLASIFICADORES", SELECTORES["btn_guardar_clasificadores"]
        )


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

    if _es_puesto_comisionable_ventas(puesto_nom):
        await on_progress(64, "Configurando agente comisionable...")
        await _configurar_agente_comisionable(page)

    await on_progress(70, "Llenando datos generales y posición...")
    clave_usuario = correo_clave.split("@")[0] if "@" in correo_clave else correo_clave
    email_usuario = correo_clave if "@" in correo_clave else f"{clave_usuario}@velas.com"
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

    for g in puesto_cfg.get("grupos") or []:
        if g:
            await _asignar_grupos(page, str(g))

    clasificadores = puesto_cfg.get("clasificadores") or {}
    if clasificadores:
        await on_progress(88, "Asignando clasificadores del puesto...")
        await _asignar_clasificadores(page, clasificadores)

    if guardar_prod:
        await on_progress(95, "Guardando usuario en Aryve...")
        await click_guardar_aryve(page)
        await asyncio.sleep(2.5)

    url_final = page.url
    m_id = re.search(r"(?:[?&]id=|/usuarios/)(\d+)", url_final)
    id_aryve_creado = m_id.group(1) if m_id else ""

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
                args=["--disable-dev-shm-usage", "--no-sandbox"],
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
                args=["--disable-dev-shm-usage", "--no-sandbox"],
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
                args=["--disable-dev-shm-usage", "--no-sandbox"],
            )
            context = await browser.new_context(
                ignore_https_errors=True,
                viewport={"width": 1440, "height": 900},
            )
            page = await context.new_page()

            try:
                await on_progress(25, "Iniciando sesión en Aryve...")
                await iniciar_sesion_aryve(page, aryve_user, aryve_pass)

                await on_progress(42, f"Abriendo perfil #{uid_clean}...")
                await page.goto(url_perfil, wait_until="domcontentloaded", timeout=60_000)
                btn_editar = page.locator(
                    "xpath=//button[contains(@class,'btn-editar') or contains(@title,'Editar')]"
                ).first
                await btn_editar.wait_for(state="visible", timeout=45_000)
                await btn_editar.click(timeout=10_000)
                await asyncio.sleep(1.0)

                await on_progress(60, "Asignando clasificadores del puesto...")
                await _asignar_clasificadores(page, clasificadores)

                await on_progress(92, "Guardando cambios en Aryve...")
                await click_guardar_aryve(page)
                await asyncio.sleep(2.5)

                return {"id_aryve": uid_clean, "puesto": puesto_nom}
            finally:
                await context.close()
                await browser.close()
