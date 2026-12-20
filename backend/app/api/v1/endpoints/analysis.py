from fastapi import APIRouter, Depends, HTTPException, status

from app.api.v1.deps import (
    get_analysis_service,
    get_recordings_repo,
    get_storage_service,
)
from app.core.security import AuthenticatedUser, get_current_user
from app.repositories.base import RecordingsRepository
from app.schemas.analysis import AnalysisResponse
from app.services.analysis_service import AnalysisService
from app.services.storage_service import StorageService

router = APIRouter(tags=["analysis"])


@router.post(
    "/recordings/{recording_id}/analyze",
    response_model=AnalysisResponse,
    summary="Run real acoustic and transcript analysis on a recording",
)
async def run_analysis(
    recording_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: RecordingsRepository = Depends(get_recordings_repo),
    storage: StorageService = Depends(get_storage_service),
    analysis_service: AnalysisService = Depends(get_analysis_service),
) -> AnalysisResponse:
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

    tr = repo.get_transcription(recording_id, user.id)
    transcript_text = (tr.get("text") if tr else None) or row.get("transcript", "")
    segments = tr.get("segments", []) if tr else []

    result = analysis_service.analyze(
        recording_id=recording_id,
        user_id=user.id,
        audio_path=audio_path,
        file_size_bytes=row["file_size_bytes"],
        transcript_text=transcript_text,
        segments=segments,
        known_duration=row.get("duration_seconds"),
    )
    saved = repo.upsert_analysis(result)
    if result["metadata"]["duration_seconds"] > 0 and not row.get("duration_seconds"):
        repo.update_recording(
            recording_id,
            user.id,
            {"duration_seconds": result["metadata"]["duration_seconds"]},
        )
    return AnalysisResponse(**saved)


@router.get(
    "/recordings/{recording_id}/analysis",
    response_model=AnalysisResponse,
    summary="Get stored acoustic analysis and grounded findings for a recording",
)
async def get_analysis(
    recording_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: RecordingsRepository = Depends(get_recordings_repo),
    storage: StorageService = Depends(get_storage_service),
    analysis_service: AnalysisService = Depends(get_analysis_service),
) -> AnalysisResponse:
    row = repo.get_recording(recording_id, user.id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recording not found.",
        )

    existing = repo.get_analysis(recording_id, user.id)
    if existing:
        return AnalysisResponse(**existing)

    # Compute on demand so users immediately see real acoustic evidence
    return await run_analysis(
        recording_id=recording_id,
        user=user,
        repo=repo,
        storage=storage,
        analysis_service=analysis_service,
    )
