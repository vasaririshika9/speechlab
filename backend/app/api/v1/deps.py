from functools import lru_cache

from app.repositories.base import RecordingsRepository
from app.repositories.supabase_repo import get_repository
from app.services.analysis_service import AnalysisService
from app.services.audio_service import AudioService
from app.services.storage_service import StorageService
from app.services.transcription_service import TranscriptionService


@lru_cache
def get_storage_service() -> StorageService:
    return StorageService()


@lru_cache
def get_audio_service() -> AudioService:
    return AudioService()


@lru_cache
def get_transcription_service() -> TranscriptionService:
    return TranscriptionService()


@lru_cache
def get_analysis_service() -> AnalysisService:
    return AnalysisService(audio_service=get_audio_service())


def get_recordings_repo() -> RecordingsRepository:
    return get_repository()
