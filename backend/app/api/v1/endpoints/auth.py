from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import settings
from app.core.security import AuthenticatedUser, get_current_user
from app.schemas.auth import AuthStatusResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get(
    "/me",
    response_model=AuthStatusResponse,
    summary="Inspect current authentication status",
)
async def get_me(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> AuthStatusResponse:
    return AuthStatusResponse(
        authenticated=user.is_authenticated,
        user_id=user.id,
        email=user.email,
        auth_required=settings.require_auth,
        persistence_backend="supabase" if settings.supabase_enabled else "sqlite",
        supabase_configured=bool(settings.supabase_url.strip()),
    )
