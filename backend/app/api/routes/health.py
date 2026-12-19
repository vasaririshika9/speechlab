from fastapi import APIRouter

from app.core.config import settings
from app.schemas.errors import ErrorResponse
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check API health",
    responses={
        422: {"model": ErrorResponse, "description": "Request validation failed"},
        500: {"model": ErrorResponse, "description": "Unexpected server error"},
    },
)
async def get_health() -> HealthResponse:
    return HealthResponse(status="ok", service=settings.app_name)
