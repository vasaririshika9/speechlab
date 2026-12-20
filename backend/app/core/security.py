import logging
from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, Query, status

from app.core.config import settings

logger = logging.getLogger(__name__)

LOCAL_DEMO_USER_ID = "00000000-0000-0000-0000-000000000001"
LOCAL_DEMO_EMAIL = "local@speechlab.dev"


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str | None = None
    is_authenticated: bool = True
    token: str | None = None


def _decode_supabase_token(token: str) -> AuthenticatedUser:
    """Verify a Supabase JWT if SUPABASE_JWT_SECRET is configured, else decode claims."""
    secret = settings.supabase_jwt_secret.strip()
    if secret:
        try:
            payload = jwt.decode(
                token,
                secret,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token has expired.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        except jwt.InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
    else:
        try:
            payload = jwt.decode(
                token,
                options={"verify_signature": False, "verify_exp": True},
            )
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token has expired.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        except jwt.InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    user_id = payload.get("sub")
    if not user_id or not isinstance(user_id, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token is missing subject claim.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return AuthenticatedUser(
        id=user_id,
        email=payload.get("email"),
        is_authenticated=True,
        token=token,
    )


def _extract_bearer_token(
    authorization: str | None,
    token_query: str | None = None,
) -> str | None:
    if authorization:
        parts = authorization.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
            return parts[1].strip()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format. Expected 'Bearer <token>'.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if token_query and token_query.strip():
        return token_query.strip()
    return None


async def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    access_token: Annotated[str | None, Query(alias="token")] = None,
) -> AuthenticatedUser:
    """Resolve the current user from Bearer JWT or fall back to local dev user if allowed."""
    token = _extract_bearer_token(authorization, access_token)
    if token:
        return _decode_supabase_token(token)

    if settings.require_auth:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return AuthenticatedUser(
        id=LOCAL_DEMO_USER_ID,
        email=LOCAL_DEMO_EMAIL,
        is_authenticated=False,
        token=None,
    )


async def get_optional_user(
    authorization: Annotated[str | None, Header()] = None,
) -> AuthenticatedUser | None:
    token = _extract_bearer_token(authorization)
    if not token:
        return None
    return _decode_supabase_token(token)
