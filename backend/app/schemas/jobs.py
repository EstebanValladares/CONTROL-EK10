from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field


class JobCreateRequest(BaseModel):
    """Solicitud para encolar una tarea en segundo plano."""

    task_type: str = Field(..., min_length=1, examples=["sync_aryve_excel"])
    payload: dict[str, Any] = Field(default_factory=dict)


class JobCreateResponse(BaseModel):
    job_id: str
    status: str
    cached: bool = False


class JobStatusResponse(BaseModel):
    job_id: str
    status: str  # queued | running | done | error
    progress: int = 0
    message: str = ""
    result: dict[str, Any] | None = None
    error: str | None = None
    updated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
