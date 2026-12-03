"""Ejecutor compatible de Playwright async en Windows (uvicorn --reload) y Linux."""
import asyncio
import sys
from typing import Any, Callable, Coroutine


async def run_playwright_coro(
    coro_factory: Callable[[], Coroutine[Any, Any, Any]],
) -> Any:
    """
    En Windows, uvicorn --reload usa SelectorEventLoop que no soporta subprocesos.
    Ejecuta la corrutina de Playwright en un ProactorEventLoop dentro de un thread
    dedicado sin bloquear FastAPI. En Linux corre directo en el loop actual.
    """
    if sys.platform != "win32":
        return await coro_factory()

    def _run_in_proactor() -> Any:
        loop = asyncio.ProactorEventLoop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(coro_factory())
        finally:
            loop.close()

    return await asyncio.to_thread(_run_in_proactor)
