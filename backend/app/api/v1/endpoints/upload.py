import logging
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.api.v1.deps import (
    get_audio_service,
    get_recordings_repo,
    get_storage_service,
)
from app.core.security import AuthenticatedUser, get_current_user
from app.repositories.base import RecordingsRepository
from app.schemas.recordings import UploadRecordingResponse
from app.services.audio_service import AudioService
from app.services.storage_service import StorageService
from app.utils.audio_utils import guess_audio_media_type, sanitize_filename

logger = logging.getLogger(__name__)

router = APIRouter(tags=["upload"])


@router.post(
    "/upload",
    response_model=UploadRecordingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and validate an audio recording",
)
async def upload_audio(
    file: Annotated[UploadFile, File(description="Audio file (WAV, MP3, M4A, FLAC, OGG, WEBM)")],
    title: Annotated[str | None, Form()] = None,
    transcript: Annotated[str | None, Form()] = None,
    is_reference: Annotated[bool, Form()] = False,
    user: AuthenticatedUser = Depends(get_current_user),
    audio_service: AudioService = Depends(get_audio_service),
    storage_service: StorageService = Depends(get_storage_service),
    repo: RecordingsRepository = Depends(get_recordings_repo),
) -> UploadRecordingResponse:
    original_filename = file.filename or "recording.wav"
    data = await file.read()

    ext = audio_service.validate_upload(
        filename=original_filename,
        content_type=file.content_type,
        data=data,
    )
    decoded = audio_service.inspect_bytes(data, ext)

    recording_id = str(uuid4())
    safe_filename = sanitize_filename(original_filename)
    resolved_title = (title or "").strip() or Path(safe_filename).stem.replace("_", " ").replace("-", " ").title()
    content_type = guess_audio_media_type(safe_filename, file.content_type or "audio/wav")

    storage_rel_path = storage_service.save_audio(
        user_id=user.id,
        recording_id=recording_id,
        original_filename=safe_filename,
        data=data,
    )

    saved = repo.create_recording(
        {
            "id": recording_id,
            "user_id": user.id,
            "title": resolved_title,
            "filename": safe_filename,
            "content_type": content_type,
            "file_size_bytes": len(data),
            "storage_path": storage_rel_path,
            "duration_seconds": decoded.duration_seconds or None,
            "sample_rate": decoded.sample_rate,
            "channels": decoded.channels,
            "upload_status": "ready",
            "transcript": (transcript or "").strip(),
            "is_reference": is_reference,
            "waveform_peaks": decoded.waveform_peaks,
        }
    )

    logger.info(
        "Uploaded recording %s (%s, %d bytes, duration=%ss) for user %s",
        recording_id,
        safe_filename,
        len(data),
        decoded.duration_seconds,
        user.id,
    )

    return UploadRecordingResponse(
        id=saved["id"],
        title=saved["title"],
        filename=saved["filename"],
        content_type=saved["content_type"],
        file_size_bytes=saved["file_size_bytes"],
        duration_seconds=saved.get("duration_seconds"),
        sample_rate=saved.get("sample_rate"),
        channels=saved.get("channels"),
        upload_status=saved["upload_status"],
        created_at=saved["created_at"],
        audio_url=f"/api/v1/recordings/{saved['id']}/audio",
    )
