"""Helpers asíncronos de Playwright para interactuar con Aryve (Select2, Paneles y DevExtreme)."""
import asyncio
import re
import unicodedata
from playwright.async_api import Page

from app.modules.usuarios.automation.selectores import ARYVE_BASE_URL, SELECTORES


def _norm_texto(val: str) -> str:
    """Normaliza espacios (incluyendo NBSP \\xa0) y convierte a mayúsculas."""
    return re.sub(r"\s+", " ", str(val or "")).strip().upper()


def _norm_sin_acentos(val: str) -> str:
    """Normaliza espacios, elimina acentos y convierte a mayúsculas."""
    limpio = "".join(
        c for c in unicodedata.normalize("NFKD", str(val or "")) if not unicodedata.combining(c)
    )
    return re.sub(r"\s+", " ", limpio).strip().upper()


async def _cerrar_select2_abiertos(page: Page) -> None:
    """Cierra cualquier Select2 abierto vía jQuery sin usar Escape (Escape cancela Edición en Aryve)."""
    try:
        await page.evaluate(
            """() => {
                if (window.jQuery) {
                    try { window.jQuery('.select2-hidden-accessible').select2('close'); } catch (e) {}
                }
            }"""
        )
    except Exception:
        pass


async def iniciar_sesion_aryve(page: Page, usuario: str, password: str) -> None:
    """Inicia sesión en Aryve en modo headless (optimizado para VM e2-micro)."""
    await page.goto(ARYVE_BASE_URL, wait_until="domcontentloaded", timeout=45_000)
    user_inp = page.locator(f"#{SELECTORES['login_user_id']}")
    await user_inp.wait_for(state="visible", timeout=25_000)
    await user_inp.fill(usuario)
    await page.fill(f"#{SELECTORES['login_pass_id']}", password)
    await page.click(f"#{SELECTORES['login_submit_id']}")
    try:
        await user_inp.wait_for(state="hidden", timeout=35_000)
    except Exception:
        pass
    try:
        await page.locator("button.ek-bg-disparador, .page-header").first.wait_for(
            state="visible", timeout=20_000
        )
    except Exception:
        pass
    await asyncio.sleep(1.5)


async def seleccionar_opcion_select2(
    page: Page,
    container_id: str,
    texto_a_elegir: str,
) -> bool:
    """Selecciona una opción en un dropdown Select2 haciendo clic real en la UI (dispara select2:select en React)."""
    texto = str(texto_a_elegir or "").strip()
    if not texto:
        return False

    # 1. Vía principal UI: abrir Select2, buscar y hacer clic real en <li class="select2-results__option">
    try:
        container = page.locator(f"#{container_id}").first
        await container.wait_for(state="visible", timeout=6_000)
        await container.evaluate("el => el.scrollIntoView({block: 'center'})")
        await container.click(timeout=4_000)
        for _ in range(15):
            if await page.locator("span.select2-container--open").count() > 0:
                break
            await asyncio.sleep(0.2)

        search = page.locator(
            "xpath=//span[contains(@class,'select2-container--open')]//input[contains(@class,'select2-search__field')]"
        ).first
        if await search.count() > 0 and await search.is_visible():
            await search.fill(texto, timeout=3_000)
            await asyncio.sleep(0.5)

        opciones = page.locator(
            "xpath=//li[contains(@class,'select2-results__option') and not(@role='group') and not(contains(@class,'loading')) and not(contains(@class,'select2-results__message'))]"
        )
        sin_resultados = page.locator(
            "xpath=//li[contains(@class,'select2-results__message') and not(contains(@class,'loading'))]"
        )
        cargando = page.locator("xpath=//li[contains(@class,'loading-results')]")
        for _ in range(32):
            if await cargando.count() == 0:
                if await opciones.count() > 0:
                    break
                if await sin_resultados.count() > 0 and await sin_resultados.first.is_visible():
                    break
            await asyncio.sleep(0.25)
        texts = await opciones.all_inner_texts()
        target_up = _norm_texto(texto)
        target_na = _norm_sin_acentos(texto)
        best_idx = -1

        for idx, raw_t in enumerate(texts):
            t = _norm_texto(raw_t)
            if not t or "SELECCIONE" in t or "NO SE ENCONTRARON" in t or "BUSCANDO" in t:
                continue
            if t == target_up or _norm_sin_acentos(raw_t) == target_na:
                best_idx = idx
                break
        # 2da prioridad: coincidencia exacta del nombre quitando el badge de clave inicial (ej. "VENT VENTAS" == "VENTAS")
        if best_idx == -1:
            for idx, raw_t in enumerate(texts):
                t = _norm_texto(raw_t)
                if not t or "SELECCIONE" in t or "NO SE ENCONTRARON" in t or "BUSCANDO" in t:
                    continue
                partes_linea = [_norm_texto(p) for p in str(raw_t).splitlines() if _norm_texto(p)]
                sin_prefijo = t.split(" ", 1)[1].strip() if " " in t else ""
                sin_prefijo_na = _norm_sin_acentos(sin_prefijo)
                if (
                    target_up in partes_linea
                    or sin_prefijo == target_up
                    or (target_na and sin_prefijo_na == target_na)
                ):
                    best_idx = idx
                    break
        if best_idx == -1:
            for idx, raw_t in enumerate(texts):
                t = _norm_texto(raw_t)
                t_na = _norm_sin_acentos(raw_t)
                if not t or "SELECCIONE" in t or "NO SE ENCONTRARON" in t or "BUSCANDO" in t:
                    continue
                if target_up in t or t in target_up or (target_na and (target_na in t_na or t_na in target_na)):
                    best_idx = idx
                    break

        if best_idx >= 0:
            try:
                await opciones.nth(best_idx).click(timeout=4_000, no_wait_after=True)
            except Exception:
                await opciones.nth(best_idx).evaluate("el => el.click()")
            await asyncio.sleep(0.45)
            return True

        await _cerrar_select2_abiertos(page)
        await asyncio.sleep(0.15)
    except Exception:
        await _cerrar_select2_abiertos(page)

    # 2. Fallback JS si el contenedor UI no abrió opciones
    select_id = container_id.replace("select2-", "").replace("-container", "")
    selected = await page.evaluate(
        """([selectId, targetText]) => {
            let sel = document.getElementById(selectId);
            if (!sel) {
                const all = document.getElementsByTagName('select');
                for (const s of all) {
                    if (s.id && s.id.includes(selectId)) { sel = s; break; }
                }
            }
            if (!sel || !sel.options || sel.options.length === 0) return false;

            const clean = targetText.trim().toUpperCase();
            let idx = -1;
            for (let i = 0; i < sel.options.length; i++) {
                const t = (sel.options[i].text || '').trim().toUpperCase();
                if (t && !t.includes('SELECCIONE') && (t === clean || t.includes(clean) || clean.includes(t))) {
                    idx = i;
                    break;
                }
            }
            if (idx === -1) return false;

            sel.selectedIndex = idx;
            const opt = sel.options[idx];
            if (window.jQuery) {
                const $sel = window.jQuery(sel);
                $sel.val(opt.value).trigger('change');
                $sel.trigger({ type: 'select2:select', params: { data: { id: opt.value, text: opt.text, element: opt } } });
            } else {
                sel.dispatchEvent(new Event('change', { bubbles: true }));
            }
            return true;
        }""",
        [select_id, texto],
    )
    if selected:
        await asyncio.sleep(0.25)
        return True
    return False


async def seleccionar_primera_opcion_select2(page: Page, container_id: str) -> bool:
    """Selecciona la primera opción válida (distinta de 'Seleccione...') haciendo clic real en Select2."""
    try:
        container = page.locator(f"#{container_id}")
        await container.scroll_into_view_if_needed(timeout=4_000)
        await container.click(timeout=4_000)
        await asyncio.sleep(0.55)

        search = page.locator(
            "xpath=//span[contains(@class,'select2-container--open')]//input[contains(@class,'select2-search__field')]"
        ).first
        if await search.count() > 0 and await search.is_visible():
            await search.fill("", timeout=2_000)
            await asyncio.sleep(0.35)

        opts = page.locator(
            "xpath=//ul[contains(@class,'select2-results__options')]/li[contains(@class,'select2-results__option') and not(contains(@class,'loading')) and not(contains(@class,'select2-results__message'))]"
        )
        cnt = await opts.count()
        for i in range(cnt):
            txt = (await opts.nth(i).inner_text()).strip().upper()
            if txt and "SELECCIONE" not in txt and "NO SE ENCONTRARON" not in txt and "BUSCANDO" not in txt:
                await opts.nth(i).click(timeout=3_000)
                await asyncio.sleep(0.3)
                return True
        await _cerrar_select2_abiertos(page)
    except Exception:
        await _cerrar_select2_abiertos(page)
    return False


async def seleccionar_posicion_disponible(
    page: Page,
    container_id: str,
    nombre_puesto: str,
) -> bool:
    """
    Abre el desplegable de POSICIÓN en Aryve (AJAX Select2), ignora 'Sin Posición'
    y selecciona la opción POS-XXXX más reciente que coincida con el puesto.
    """
    puesto_obj = (nombre_puesto or "").strip().upper()
    try:
        container = page.locator(f"#{container_id}")
        await container.scroll_into_view_if_needed(timeout=4_000)
        await container.click(timeout=4_000)

        opciones_xpath = (
            "//ul[contains(@class,'select2-results__options')]"
            "/li[contains(@class,'select2-results__option')"
            " and not(contains(@class,'loading'))"
            " and not(contains(@class,'select2-results__message'))]"
        )

        candidatos: list[tuple[int, str]] = []
        for _ in range(8):
            await asyncio.sleep(0.2)
            texts = await page.locator(f"xpath={opciones_xpath}").all_inner_texts()
            candidatos = [
                (idx, txt.strip().upper())
                for idx, txt in enumerate(texts)
                if txt.strip() and "SIN POSICI" not in txt.strip().upper()
            ]
            if candidatos:
                break

        if not candidatos and puesto_obj:
            search = page.locator(
                "xpath=//span[contains(@class,'select2-container--open')]//input[contains(@class,'select2-search__field')]"
            ).first
            if await search.count() > 0:
                await search.fill(puesto_obj)
                for _ in range(8):
                    await asyncio.sleep(0.2)
                    texts = await page.locator(f"xpath={opciones_xpath}").all_inner_texts()
                    candidatos = [
                        (idx, txt.strip().upper())
                        for idx, txt in enumerate(texts)
                        if txt.strip() and "SIN POSICI" not in txt.strip().upper()
                    ]
                    if candidatos:
                        break

        if not candidatos:
            await _cerrar_select2_abiertos(page)
            return False

        def _score(item: tuple[int, str]) -> tuple[int, int]:
            _, txt_up = item
            coincide = 1 if (puesto_obj and puesto_obj in txt_up) else 0
            m = re.search(r"POS-(\d+)", txt_up)
            num_pos = int(m.group(1)) if m else 0
            return (coincide, num_pos)

        best_idx, _ = max(candidatos, key=_score)
        await page.locator(f"xpath={opciones_xpath}").nth(best_idx).click(timeout=3_000)
        await asyncio.sleep(0.2)
        return True
    except Exception:
        await _cerrar_select2_abiertos(page)
        return False


def _panel_locator(page: Page, nombre_seccion: str):
    nombre_upper = nombre_seccion.upper()
    return page.locator(
        f"xpath=//div[contains(@class,'panel-heading') and contains(translate(.,'abcdefghijklmnopqrstuvwxyz','ABCDEFGHIJKLMNOPQRSTUVWXYZ'),'{nombre_upper}')]/ancestor::div[contains(@class,'panel')][1]"
    ).first


async def abrir_panel(page: Page, nombre_seccion: str) -> bool:
    for _intento in range(3):
        panel = _panel_locator(page, nombre_seccion)
        try:
            clases = await panel.get_attribute("class", timeout=10_000) or ""
            if "panel-edit" in clases:
                return True
            btn_agregar = panel.locator(
                "xpath=.//div[contains(@class,'actions') or contains(@class,'tools')]//button[@title='Agregar' or contains(@class,'btn-ico-ek') or .//i[contains(@class,'plus')]]"
            ).first
            await btn_agregar.evaluate("el => el.scrollIntoView({block: 'center'})")
            try:
                await btn_agregar.click(timeout=5_000, no_wait_after=True)
            except Exception:
                await btn_agregar.evaluate("el => el.click()")
            for _ in range(25):
                await asyncio.sleep(0.2)
                clases_act = await _panel_locator(page, nombre_seccion).get_attribute("class") or ""
                if "panel-edit" in clases_act:
                    await asyncio.sleep(0.25)
                    return True
        except Exception:
            await asyncio.sleep(0.4)
    return False


async def cancelar_y_cerrar_panel(page: Page, nombre_seccion: str) -> None:
    await _cerrar_select2_abiertos(page)
    panel = _panel_locator(page, nombre_seccion)
    try:
        clases = await panel.get_attribute("class", timeout=2_000) or ""
        if "panel-edit" in clases:
            btn = panel.locator(
                "xpath=.//button[contains(@title,'Regresar') or contains(@title,'Cancelar')]"
            ).first
            try:
                await btn.click(timeout=2_000)
            except Exception:
                await btn.evaluate("el => el.click()")
            await asyncio.sleep(0.25)
    except Exception:
        pass


async def guardar_y_cerrar_panel(page: Page, nombre_seccion: str, btn_id: str) -> bool:
    await _cerrar_select2_abiertos(page)

    try:
        clicked = False
        if btn_id:
            btn_loc = page.locator(f"#{btn_id}").first
            if await btn_loc.count() > 0:
                try:
                    await btn_loc.evaluate("el => el.scrollIntoView({block: 'center'})")
                    await btn_loc.click(timeout=4_000, no_wait_after=True)
                except Exception:
                    await btn_loc.evaluate("el => el.click()")
                clicked = True

        if not clicked:
            panel = _panel_locator(page, nombre_seccion)
            btn = panel.locator(
                "xpath=.//button[contains(@id,'saveButtonKey') or contains(@title,'Guardar') or .//i[contains(@class,'check')]]"
            ).first
            try:
                await btn.click(timeout=4_000, no_wait_after=True)
            except Exception:
                await btn.evaluate("el => el.click()")

        for _ in range(60):
            await asyncio.sleep(0.25)
            clases = await _panel_locator(page, nombre_seccion).get_attribute("class") or ""
            if "panel-view" in clases and "panel-edit" not in clases:
                await asyncio.sleep(0.2)
                return True
    except Exception:
        pass

    await cancelar_y_cerrar_panel(page, nombre_seccion)
    return False


async def leer_contador_panel(page: Page, nombre_seccion: str) -> int:
    """Lee el contador numérico del encabezado del panel (ej. 'CLASIFICADORES 36' -> 36)."""
    try:
        panel = _panel_locator(page, nombre_seccion)
        if await panel.count() == 0:
            return 0
        txt = await panel.locator(".panel-heading").first.inner_text(timeout=3_000)
        m = re.search(r"(\d+)", txt or "")
        return int(m.group(1)) if m else 0
    except Exception:
        return 0


async def marcar_clasificadores_hijos_lote(page: Page, hijos: list[str]) -> int:
    """
    Marca en lote los clasificadores hijos dentro del panel CLASIFICADORES.
    Nota: DevExtreme DataGrid con columnas fijas superpone dos tablas y deja oculto el <i>
    en la tabla de datos; por eso se invoca ic.click() vía JS directo sobre la fila coincidente.
    """
    limpios = [_norm_texto(h) for h in hijos if _norm_texto(h)]
    if not limpios:
        return 0

    panel = _panel_locator(page, "CLASIFICADORES")
    # Dar margen inicial para que DevExtreme dispare el recargado AJAX tras elegir TipoClasificador
    await asyncio.sleep(0.5)
    tiene_filas = False
    loadpanel = panel.locator(".dx-loadpanel-content")
    nodata = panel.locator(".dx-datagrid-nodata")
    for step in range(40):
        cargando_grid = await loadpanel.count() > 0 and await loadpanel.first.is_visible()
        if not cargando_grid and await panel.locator("tr.dx-data-row").count() > 0:
            tiene_filas = True
            break
        if step >= 6 and not cargando_grid and await nodata.count() > 0 and await nodata.first.is_visible():
            break
        await asyncio.sleep(0.25)

    if not tiene_filas:
        return 0
    await asyncio.sleep(0.2)

    js_mark_batch = """(el, targets) => {
        const norm = (s) => (s || '').replace(/\\s+/g, ' ').trim().toUpperCase();
        const stripAcc = (s) => norm(s).normalize('NFD').replace(/[\\u0300-\\u036f]/g, '');
        const rows = Array.from(el.querySelectorAll('tr.dx-data-row'));
        const hasPagination = el.querySelectorAll('.dx-pages .dx-page').length > 1 || rows.length >= 20;
        const remaining = [];

        for (const target of targets) {
            const tNorm = norm(target);
            const tStrip = stripAcc(target);
            let matched = false;

            for (const r of rows) {
                const cells = Array.from(r.querySelectorAll('td')).map(c => norm(c.innerText));
                const cellsStrip = cells.map(c => stripAcc(c));
                if (cells.includes(tNorm) || (tStrip && cellsStrip.includes(tStrip))) {
                    const ic = r.querySelector('i[onclick*="dgOnClickSelect"], i.fa-square, i.fa-check-square, i.fa-check');
                    if (ic) {
                        matched = true;
                        const title = (ic.getAttribute('title') || '').trim();
                        const cls = (ic.getAttribute('class') || '').trim();
                        const yaMarcado = (title.includes('Seleccionado') && !title.includes('No Seleccionado')) ||
                                          (cls.includes('fa-check') && !cls.includes('fa-square'));
                        if (!yaMarcado) {
                            ic.click();
                        }
                        break;
                    }
                }
            }
            if (!matched) {
                remaining.push(target);
            }
        }
        return { remaining, hasPagination };
    }"""

    # 1. Pasada rápida en lote sobre las filas ya presentes en el DOM
    batch_res = await panel.evaluate(js_mark_batch, limpios)
    faltantes: list[str] = batch_res["remaining"]
    tiene_paginacion: bool = bool(batch_res["hasPagination"])
    marcados = len(limpios) - len(faltantes)

    # 2. Solo si la tabla tiene paginación (ej. DESARROLLOS), buscar faltantes;
    # si no hay paginación, los que no estén simplemente ya no existen en Aryve y se ignoran al instante.
    if faltantes and tiene_paginacion:
        inp = panel.locator(
            "input[aria-label='Buscar en la tabla de datos'], input.dx-texteditor-input"
        ).first
        if await inp.count() > 0 and await inp.is_visible():
            for clave in faltantes:
                try:
                    await inp.fill(clave, timeout=2_500)
                    await asyncio.sleep(0.55)
                    single_res = await panel.evaluate(js_mark_batch, [clave])
                    if not single_res["remaining"]:
                        marcados += 1
                except Exception:
                    continue

    await asyncio.sleep(0.15)
    return marcados


async def buscar_y_marcar_clasificador_hijo(page: Page, clave_hijo: str) -> bool:
    return (await marcar_clasificadores_hijos_lote(page, [clave_hijo])) > 0


async def click_guardar_aryve(page: Page) -> None:
    """Localiza y presiona el botón global Guardar (Alt+G / btn-editing) de la barra superior de Aryve."""
    selectors = [
        "button.btn-editing[aria-label*='Guardar']:not([id*='saveButtonKey'])",
        "button.btn-editing[data-tip*='Guardar']:not([id*='saveButtonKey'])",
        "button.btn-editing[title*='Guardar']:not([id*='saveButtonKey'])",
        "button.btn-editing[data-original-title*='Guardar']:not([id*='saveButtonKey'])",
        "div.page-bar-button button:has(i.icon-cloud-upload)",
        "div.page-bar-button a:has(i.icon-cloud-upload)",
        "button:has(i.icon-cloud-upload):not([id*='saveButtonKey'])",
        "a:has(i.icon-cloud-upload)",
        "button.btn-guardar:not([id*='saveButtonKey']), a.btn-guardar",
        "button[aria-label*='Guardar']:not([id*='saveButtonKey'])",
        "button[data-tip*='Guardar']:not([id*='saveButtonKey'])",
        "button[title*='Guardar']:not([id*='saveButtonKey'])",
        "button[data-original-title*='Guardar']:not([id*='saveButtonKey'])",
        "button:has(i.fa-save):not([id*='saveButtonKey'])",
        "button:has(i.fa-floppy-o):not([id*='saveButtonKey'])",
    ]
    url_antes = page.url
    era_nuevo = "id?nuevo" in url_antes

    for _ in range(30):
        if era_nuevo and "id?nuevo" not in page.url and re.search(r"/\d+\b", page.url):
            return

        targets = [page, *page.frames]
        for scope in targets:
            for sel in selectors:
                loc = scope.locator(sel)
                try:
                    count = await loc.count()
                except Exception:
                    continue
                for idx in range(count):
                    el = loc.nth(idx)
                    try:
                        if not await el.is_visible():
                            continue
                        await el.scroll_into_view_if_needed(timeout=2_000)
                        try:
                            await el.click(timeout=5_000, no_wait_after=True)
                            return
                        except Exception:
                            if era_nuevo and "id?nuevo" not in page.url:
                                return
                            try:
                                if await el.count() > 0:
                                    await el.evaluate("node => node.click()")
                                    return
                            except Exception:
                                if era_nuevo and "id?nuevo" not in page.url:
                                    return
                                continue
                    except Exception:
                        continue
        await asyncio.sleep(0.5)

    if era_nuevo and "id?nuevo" not in page.url and re.search(r"/\d+\b", page.url):
        return

    raise RuntimeError(f"No se encontró el botón Guardar en Aryve (URL: {page.url}).")
