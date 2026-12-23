from contextlib import asynccontextmanager
from typing import AsyncGenerator
from arq import create_pool
from arq.connections import RedisSettings
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from app.api.v1 import health, jobs
from app.core.config import get_settings
from app.core.sqlite_store import init_sqlite_schema
from app.modules.chat.router import router as chat_router
from app.modules.ek9_ek10.router import router as ek9_ek10_router
from app.modules.escalatorias.router import router as escalatorias_router
from app.modules.login.router import router as login_router
from app.modules.mapeo.router import router as mapeo_router
from app.modules.mapeo.service import iniciar_demonio_mapeo
from app.modules.orden_compra.router import router as orden_compra_router
from app.modules.ppto_kontrol.programador import iniciar_demonio_programador_pk
from app.modules.ppto_kontrol.router import router as ppto_kontrol_router
from app.modules.proveedores.router import router as proveedores_router
from app.modules.puffy.router import router as puffy_router
from app.modules.proyectos.router import router as proyectos_router
from app.modules.proyectos_gestion.router import router as proyectos_gestion_router
from app.modules.usuarios.router import router as usuarios_router

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    init_sqlite_schema()
    iniciar_demonio_mapeo(30)
    iniciar_demonio_programador_pk(20)
    app.state.redis = None
    app.state.arq_pool = None
    try:
        redis = Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_db,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
        await redis.ping()
        app.state.redis = redis
        app.state.arq_pool = await create_pool(
            RedisSettings(
                host=settings.redis_host,
                port=settings.redis_port,
                database=settings.redis_db,
            )
        )
    except Exception as exc:
        print(f"[Startup] Redis no disponible ({exc}). Login/Firestore sigue operativo; cola ARQ en espera.")

    try:
        yield
    finally:
        if app.state.arq_pool is not None:
            await app.state.arq_pool.close()
        if app.state.redis is not None:
            await app.state.redis.aclose()


app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api/v1")
app.include_router(jobs.router, prefix="/api/v1")
app.include_router(login_router, prefix="/api/v1")
app.include_router(proyectos_router, prefix="/api/v1")
app.include_router(usuarios_router, prefix="/api/v1")
app.include_router(escalatorias_router, prefix="/api/v1")
app.include_router(mapeo_router, prefix="/api/v1")
app.include_router(chat_router, prefix="/api/v1")
app.include_router(ek9_ek10_router, prefix="/api/v1")
app.include_router(orden_compra_router, prefix="/api/v1")
app.include_router(proveedores_router, prefix="/api/v1")
app.include_router(puffy_router, prefix="/api/v1")
app.include_router(proyectos_gestion_router, prefix="/api/v1")
app.include_router(ppto_kontrol_router, prefix="/api/v1")
