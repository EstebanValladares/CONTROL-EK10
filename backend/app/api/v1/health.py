from fastapi import APIRouter

from app.core.firebase_client import FirebaseClient

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, object]:
    return {
        "status": "ok",
        "firestore_quota_exceeded": FirebaseClient.is_quota_exceeded(),
    }
