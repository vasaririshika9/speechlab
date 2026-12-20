from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse

from app.api.v1.deps import get_recordings_repo, get_storage_service
from app.core.security import AuthenticatedUser, get_current_user
from app.repositories.base import RecordingsRepository
from app.schemas.recordings import (
    DashboardMetricsResponse,
    DeleteRecordingResponse,
    RecordingDetail,
    RecordingListResponse,
    RecordingSummary,
    RecordingUpdateRequest,
)
from app.services.storage_service import StorageService

router = APIRouter(prefix="/recordings", tags=["recordings"])


def _to_summary(row: dict) -> RecordingSummary:
    return RecordingSummary(
        id=row["id"],
        user_id=row["user_id"],
        title=row["title"],
        filename=row["filename"],
        content_type=row["content_type"],
        file_size_bytes=row["file_size_bytes"],
        duration_seconds=row.get("duration_seconds"),
        sample_rate=row.get("sample_rate"),
        channels=row.get("channels"),
        upload_status=row.get("upload_status", "ready"),
        transcription_status=row.get("transcription_status", "pending"),
        analysis_status=row.get("analysis_status", "pending"),
        language=row.get("language"),
        word_count=row.get("word_count"),
        speaking_rate_wpm=row.get("speaking_rate_wpm"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        audio_url=f"/api/v1/recordings/{row['id']}/audio",
        is_reference=bool(row.get("is_reference", False)),
    )


@router.get(
    "/dashboard",
    response_model=DashboardMetricsResponse,
    summary="Get aggregated speaking progress metrics for the current user",
)
async def get_dashboard_metrics(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: RecordingsRepository = Depends(get_recordings_repo),
) -> DashboardMetricsResponse:
    data = repo.get_dashboard_data(user.id)
    return DashboardMetricsResponse(**data)


@router.get(
    "",
    response_model=RecordingListResponse,
    summary="List recordings for the current user",
)
async def list_recordings(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: RecordingsRepository = Depends(get_recordings_repo),
) -> RecordingListResponse:
    rows = repo.list_recordings(user.id)
    items = [_to_summary(r) for r in rows]
    return RecordingListResponse(items=items, total=len(items))


@router.get(
    "/{recording_id}",
    response_model=RecordingDetail,
    summary="Get recording metadata and waveform",
)
async def get_recording(
    recording_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: RecordingsRepository = Depends(get_recordings_repo),
) -> RecordingDetail:
    row = repo.get_recording(recording_id, user.id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recording not found.",
        )
    summary = _to_summary(row)
    return RecordingDetail(
        **summary.model_dump(),
        transcript=row.get("transcript", ""),
        waveform_peaks=row.get("waveform_peaks", []),
    )


@router.patch(
    "/{recording_id}",
    response_model=RecordingDetail,
    summary="Update recording title, transcript, or reference flag",
)
async def update_recording(
    recording_id: str,
    payload: RecordingUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: RecordingsRepository = Depends(get_recordings_repo),
) -> RecordingDetail:
    updated = repo.update_recording(
        recording_id,
        user.id,
        payload.model_dump(exclude_none=True),
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recording not found.",
        )
    summary = _to_summary(updated)
    return RecordingDetail(
        **summary.model_dump(),
        transcript=updated.get("transcript", ""),
        waveform_peaks=updated.get("waveform_peaks", []),
    )


@router.get(
    "/{recording_id}/audio",
    summary="Stream the original recording audio with range/seek support",
)
async def stream_recording_audio(
    recording_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: RecordingsRepository = Depends(get_recordings_repo),
    storage: StorageService = Depends(get_storage_service),
) -> FileResponse:
    row = repo.get_recording(recording_id, user.id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recording not found.",
        )
    try:
        audio_path = storage.get_audio_path(row["storage_path"])
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio file is missing from storage.",
        ) from exc

    return FileResponse(
        path=str(audio_path),
        media_type=row["content_type"],
        filename=row["filename"],
    )


@router.delete(
    "/{recording_id}",
    response_model=DeleteRecordingResponse,
    summary="Delete a recording and its stored audio file",
)
async def delete_recording(
    recording_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: RecordingsRepository = Depends(get_recordings_repo),
    storage: StorageService = Depends(get_storage_service),
) -> DeleteRecordingResponse:
    deleted = repo.delete_recording(recording_id, user.id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recording not found.",
        )
    storage.delete_audio(deleted["storage_path"])
    return DeleteRecordingResponse(id=recording_id)
