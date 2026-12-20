from fastapi import APIRouter

from app.api.v1.endpoints import (
    analysis,
    auth,
    health,
    recordings,
    transcription,
    upload,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(upload.router)
api_v1_router.include_router(recordings.router)
api_v1_router.include_router(transcription.router)
api_v1_router.include_router(analysis.router)
