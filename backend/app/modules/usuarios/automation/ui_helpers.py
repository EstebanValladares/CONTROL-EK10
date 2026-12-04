"""Helpers asíncronos de Playwright para interactuar con Aryve (Select2, Paneles y DevExtreme)."""
import asyncio
import re
from playwright.async_api import Page

from app.modules.usuarios.automation.selectores import ARYVE_BASE_URL, SELECTORES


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
    await asyncio.sleep(2.0)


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
        container = page.locator(f"#{container_id}")
        await container.scroll_into_view_if_needed(timeout=4_000)
        await container.click(timeout=4_000)
        await asyncio.sleep(0.35)

        search = page.locator(
            "xpath=//span[contains(@class,'select2-container--open')]//input[contains(@class,'select2-search__field')]"
        ).first
        if await search.count() > 0 and await search.is_visible():
            await search.fill(texto, timeout=3_000)
            await asyncio.sleep(0.55)

        opciones = page.locator(
            "xpath=//ul[contains(@class,'select2-results__options')]/li[contains(@class,'select2-results__option') and not(contains(@class,'loading')) and not(contains(@class,'select2-results__message'))]"
        )
        texts = await opciones.all_inner_texts()
        target_up = texto.upper()
        best_idx = -1

        for idx, raw_t in enumerate(texts):
            t = raw_t.strip().upper()
            if not t or "SELECCIONE" in t or "NO SE ENCONTRARON" in t or "BUSCANDO" in t:
                continue
            if t == target_up:
                best_idx = idx
                break
        if best_idx == -1:
            for idx, raw_t in enumerate(texts):
                t = raw_t.strip().upper()
                if not t or "SELECCIONE" in t or "NO SE ENCONTRARON" in t or "BUSCANDO" in t:
                    continue
                if target_up in t or t in target_up:
                    best_idx = idx
                    break

        if best_idx >= 0:
            await opciones.nth(best_idx).click(timeout=3_000)
            await asyncio.sleep(0.3)
            return True

        await page.keyboard.press("Escape")
        await asyncio.sleep(0.15)
    except Exception:
        try:
            await page.keyboard.press("Escape")
        except Exception:
            pass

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
        await page.keyboard.press("Escape")
    except Exception:
        try:
            await page.keyboard.press("Escape")
        except Exception:
            pass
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
            await page.keyboard.press("Escape")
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
        await page.keyboard.press("Escape")
        return False


def _panel_locator(page: Page, nombre_seccion: str):
    nombre_upper = nombre_seccion.upper()
    return page.locator(
        f"xpath=//div[contains(@class,'panel-heading') and contains(translate(.,'abcdefghijklmnopqrstuvwxyz','ABCDEFGHIJKLMNOPQRSTUVWXYZ'),'{nombre_upper}')]/ancestor::div[contains(@class,'panel')][1]"
    ).first


async def abrir_panel(page: Page, nombre_seccion: str) -> bool:
    panel = _panel_locator(page, nombre_seccion)
    try:
        clases = await panel.get_attribute("class", timeout=10_000) or ""
        if "panel-edit" in clases:
            return True
        btn_agregar = panel.locator(
            "xpath=.//div[contains(@class,'actions') or contains(@class,'tools')]//button[@title='Agregar' or contains(@class,'btn-ico-ek') or .//i[contains(@class,'plus')]]"
        ).first
        await btn_agregar.scroll_into_view_if_needed(timeout=4_000)
        await btn_agregar.click(timeout=10_000)
        await asyncio.sleep(0.4)
        return True
    except Exception:
        return False


async def cancelar_y_cerrar_panel(page: Page, nombre_seccion: str) -> None:
    await page.keyboard.press("Escape")
    panel = _panel_locator(page, nombre_seccion)
    try:
        clases = await panel.get_attribute("class", timeout=2_000) or ""
        if "panel-edit" in clases:
            btn = panel.locator(
                "xpath=.//button[contains(@title,'Regresar') or contains(@title,'Cancelar')]"
            ).first
            await btn.click(timeout=2_000)
    except Exception:
        pass


async def guardar_y_cerrar_panel(page: Page, nombre_seccion: str, btn_id: str) -> bool:
    await page.keyboard.press("Escape")
    try:
        if btn_id and await page.locator(f"#{btn_id}").is_visible(timeout=1_500):
            await page.click(f"#{btn_id}")
        else:
            panel = _panel_locator(page, nombre_seccion)
            btn = panel.locator(
                "xpath=.//button[contains(@id,'saveButtonKey') or .//i[contains(@class,'check')]]"
            ).first
            await btn.click(timeout=3_000)

        for _ in range(30):
            await asyncio.sleep(0.1)
            clases = await _panel_locator(page, nombre_seccion).get_attribute("class") or ""
            if "panel-view" in clases and "panel-edit" not in clases:
                return True
    except Exception:
        pass

    await cancelar_y_cerrar_panel(page, nombre_seccion)
    return False


async def buscar_y_marcar_clasificador_hijo(page: Page, clave_hijo: str) -> bool:
    clave = str(clave_hijo or "").strip()
    if not clave:
        return True
    try:
        inp = page.locator("xpath=(//input[@aria-label='Buscar en la tabla de datos'])[last()]")
        if await inp.is_visible(timeout=2_500):
            await inp.fill(clave)
            await asyncio.sleep(0.35)

        fila = page.locator(
            f"xpath=//tr[contains(@class,'dx-row') and not(contains(@class,'dx-header-row')) and .//td[contains(translate(normalize-space(),'abcdefghijklmnopqrstuvwxyz','ABCDEFGHIJKLMNOPQRSTUVWXYZ'),'{clave.upper()}')]]"
        ).first
        icono = fila.locator("xpath=.//i[contains(@class,'fa-square') or contains(@class,'fa-check')]").first
        cls = await icono.get_attribute("class", timeout=3_000) or ""
        if "fa-check" in cls and "fa-square-o" not in cls:
            return True
        await icono.click(timeout=3_000)
        await asyncio.sleep(0.2)
        return True
    except Exception:
        return False


async def click_guardar_aryve(page: Page) -> None:
    """Localiza y presiona el botón Guardar (Alt+G / icon-cloud-upload) en Aryve."""
    selectors = [
        "button[aria-label*='Guardar']",
        "button[data-tip*='Guardar']",
        "div.page-bar-button button:has(i.icon-cloud-upload)",
        "button:has(i.icon-cloud-upload)",
        "button[title*='Guardar']",
    ]
    targets = [page, *page.frames]
    for scope in targets:
        for sel in selectors:
            loc = scope.locator(sel).first
            try:
                if await loc.count() > 0:
                    await loc.wait_for(state="visible", timeout=3_000)
                    await loc.scroll_into_view_if_needed(timeout=2_000)
                    try:
                        await loc.click(timeout=4_000)
                    except Exception:
                        await loc.evaluate("el => el.click()")
                    return
            except Exception:
                continue

    raise RuntimeError(f"No se encontró el botón Guardar en Aryve (URL: {page.url}).")
