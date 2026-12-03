"""Orquestador Playwright (headless en segundo plano) para alta y guardado de Posiciones en Aryve."""
import asyncio
from typing import Any, Awaitable, Callable
from playwright.async_api import async_playwright

from app.core.aryve_client import get_aryve_credentials
from app.modules.usuarios.automation.selectores import (
    ARYVE_POSICIONES_NUEVO_URL,
    ARYVE_POSICIONES_URL,
    SELECTORES_POSICION,
)
from app.modules.usuarios.automation.ui_helpers import (
    click_guardar_aryve,
    iniciar_sesion_aryve,
    seleccionar_opcion_select2,
    seleccionar_primera_opcion_select2,
)

_POSICION_SEMAPHORE = asyncio.Semaphore(1)

ProgressCallback = Callable[[int, str], Awaitable[None]]


async def ejecutar_alta_posicion_playwright(
    datos: dict[str, Any],
    on_progress: ProgressCallback,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    """Llena y guarda una nueva Posición/Puesto en Aryve usando Playwright headless."""
    if not aryve_user or not aryve_pass:
        aryve_user, aryve_pass = get_aryve_credentials()
    if not aryve_user or not aryve_pass:
        raise RuntimeError("Faltan credenciales de Aryve (configúralas en tu perfil o en .env).")

    clave = str(datos.get("clave") or "").strip().upper()
    nombre = str(datos.get("nombre") or "").strip().upper()
    categoria = str(datos.get("categoria") or nombre).strip().upper()
    padre = str(datos.get("padre") or "").strip().upper()
    estatus = str(datos.get("estatus") or "ACTIVO").strip().upper()

    if not clave or not nombre:
        raise RuntimeError("Clave y Nombre de la posición son obligatorios.")

    async with _POSICION_SEMAPHORE:
        await on_progress(15, "Iniciando navegador Playwright (segundo plano)...")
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
                await on_progress(30, "Iniciando sesión en Aryve...")
                await iniciar_sesion_aryve(page, aryve_user, aryve_pass)

                await on_progress(45, "Abriendo formulario de nueva posición...")
                await page.goto(ARYVE_POSICIONES_NUEVO_URL, wait_until="domcontentloaded", timeout=25_000)
                await asyncio.sleep(1.5)

                if "id?nuevo" not in page.url:
                    await page.goto(ARYVE_POSICIONES_URL, wait_until="domcontentloaded", timeout=20_000)
                    await asyncio.sleep(1.0)
                    btn_nuevo = page.locator(f"xpath={SELECTORES_POSICION['btn_nueva_posicion']}").first
                    if await btn_nuevo.count() > 0:
                        await btn_nuevo.click(timeout=5_000)
                        await asyncio.sleep(1.5)

                await on_progress(60, f"Llenando {clave} - {nombre}...")
                inp_clave = page.locator(f"#{SELECTORES_POSICION['clave']}")
                await inp_clave.wait_for(state="visible", timeout=12_000)
                await inp_clave.fill(clave)
                await page.keyboard.press("Tab")

                inp_nombre = page.locator(f"#{SELECTORES_POSICION['nombre']}")
                await inp_nombre.fill(nombre)
                await page.keyboard.press("Tab")

                await on_progress(72, "Asignando categoría...")
                ok_cat = False
                for candidato in [categoria, nombre]:
                    if candidato and not ok_cat:
                        ok_cat = await seleccionar_opcion_select2(
                            page, SELECTORES_POSICION["categoria"], candidato
                        )
                    if not ok_cat and candidato:
                        for palabra in candidato.split():
                            if len(palabra) >= 3:
                                ok_cat = await seleccionar_opcion_select2(
                                    page, SELECTORES_POSICION["categoria"], palabra
                                )
                                if ok_cat:
                                    break
                if not ok_cat:
                    await on_progress(76, "Seleccionando categoría base en Aryve...")
                    await seleccionar_primera_opcion_select2(
                        page, SELECTORES_POSICION["categoria"]
                    )

                if padre:
                    await on_progress(82, "Asignando puesto padre...")
                    await seleccionar_opcion_select2(
                        page, SELECTORES_POSICION["padre"], padre
                    )

                await asyncio.sleep(0.5)
                await on_progress(92, "Guardando posición en Aryve...")
                await click_guardar_aryve(page)
                await asyncio.sleep(3.0)

                return {
                    "clave": clave,
                    "nombre": nombre,
                    "categoria": categoria,
                    "padre": padre,
                    "estatus": estatus,
                    "url_final": page.url,
                }
            finally:
                await context.close()
                await browser.close()
