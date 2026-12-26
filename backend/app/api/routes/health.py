from fastapi import APIRouter

from app.config import APP_ENV, APP_NAME
from app.schemas.health import HealthResponse


router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=APP_NAME,
        environment=APP_ENV,
    )
