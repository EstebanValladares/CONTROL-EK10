from fastapi import APIRouter, Cookie, Header, HTTPException, Response, status

from app.core.config import get_settings
from app.modules.login.schemas import (
    AryveCredentialsRequest,
    LoginCredentialsRequest,
    RegisterCredentialsRequest,
    SessionResponse,
)
from app.modules.login.service import (
    REMEMBER_TTL_SECONDS,
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    authenticate_user,
    create_session_token,
    extract_uid_from_request,
    get_user_aryve_status,
    register_user_in_firestore,
    save_user_aryve_credentials,
    verify_session_token,
)

router = APIRouter(prefix="/login", tags=["login"])


@router.post("", response_model=SessionResponse)
async def login(body: LoginCredentialsRequest, response: Response) -> SessionResponse:
    user = await authenticate_user(body.username, body.password)
    ttl = REMEMBER_TTL_SECONDS if body.remember_me else SESSION_TTL_SECONDS
    token = create_session_token(user["uid"], user["nombre"], user["rol"], ttl_seconds=ttl)
    is_prod = get_settings().env == "production"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=ttl,
        httponly=True,
        samesite="none" if is_prod else "lax",
        secure=is_prod,
        path="/",
    )
    return SessionResponse(
        uid=user["uid"],
        username=user["username"],
        nombre=user["nombre"],
        rol=user["rol"],
        access_token=token,
        aryve_user=user.get("aryve_user", ""),
        has_aryve_credentials=bool(user.get("has_aryve_credentials", False)),
    )


@router.post("/register", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterCredentialsRequest, response: Response) -> SessionResponse:
    user = await register_user_in_firestore(body.username, body.nombre, body.password)
    ttl = REMEMBER_TTL_SECONDS if body.remember_me else SESSION_TTL_SECONDS
    token = create_session_token(user["uid"], user["nombre"], user["rol"], ttl_seconds=ttl)
    is_prod = get_settings().env == "production"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=ttl,
        httponly=True,
        samesite="none" if is_prod else "lax",
        secure=is_prod,
        path="/",
    )
    return SessionResponse(
        uid=user["uid"],
        username=user["username"],
        nombre=user["nombre"],
        rol=user["rol"],
        access_token=token,
        aryve_user=user.get("aryve_user", ""),
        has_aryve_credentials=bool(user.get("has_aryve_credentials", False)),
    )


@router.post("/logout")
async def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/session", response_model=SessionResponse)
async def get_session(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> SessionResponse:
    token = (
        authorization.removeprefix("Bearer ").strip()
        if authorization and authorization.startswith("Bearer ")
        else session_cookie
    )
    payload = verify_session_token(token) if token else None
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sesión inválida o expirada.")
    aryve_user, has_aryve = await get_user_aryve_status(payload["uid"])
    return SessionResponse(
        uid=payload["uid"],
        username=payload["uid"],
        nombre=payload.get("nombre", payload["uid"]),
        rol=payload.get("rol", "cliente"),
        access_token=token or "",
        aryve_user=aryve_user,
        has_aryve_credentials=has_aryve,
    )


@router.put("/aryve-credentials")
async def update_aryve_credentials(
    body: AryveCredentialsRequest,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, object]:
    uid = extract_uid_from_request(authorization, session_cookie)
    if not uid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sesión inválida o expirada.")
    saved_user = await save_user_aryve_credentials(uid, body.aryve_user, body.aryve_password)
    return {"ok": True, "aryve_user": saved_user, "has_aryve_credentials": True}
