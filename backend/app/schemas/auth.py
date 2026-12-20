from pydantic import BaseModel


class AuthStatusResponse(BaseModel):
    authenticated: bool
    user_id: str
    email: str | None = None
    auth_required: bool
    persistence_backend: str
    supabase_configured: bool
