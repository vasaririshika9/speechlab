import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status

from app.api.v1.deps import (
    get_analysis_service,
    get_recordings_repo,
    get_storage_service,
    get_transcription_service,
)
from app.core.security import AuthenticatedUser, get_current_user
from app.repositories.base import RecordingsRepository
from app.schemas.transcription import (
    TranscriptionRequest,
    TranscriptionResponse,
    TranscriptSearchMatch,
    TranscriptSearchResponse,
)
from app.services.analysis_service import AnalysisService
from app.services.storage_service import StorageService
from app.services.transcription_service import (
    TranscriptionService,
    TranscriptionUnavailableError,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["transcription"])


def _run_transcription_job(
    *,
    recording_id: str,
    user_id: str,
    storage_path: str,
    file_size_bytes: int,
    known_duration: float | None,
    language: str | None,
    model_size: str | None,
    word_timestamps: bool,
    run_analysis: bool,
    repo: RecordingsRepository,
    storage: StorageService,
    transcription_service: TranscriptionService,
    analysis_service: AnalysisService,
) -> None:
    try:
        audio_path = storage.get_audio_path(storage_path)
        result = transcription_service.transcribe_file(
            audio_path,
            language=language,
            model_size=model_size,
            word_timestamps=word_timestamps,
        )
        repo.upsert_transcription(
            {
                "recording_id": recording_id,
                "user_id": user_id,
                **result,
            }
        )
        if run_analysis:
            analysis = analysis_service.analyze(
                recording_id=recording_id,
                user_id=user_id,
                audio_path=audio_path,
                file_size_bytes=file_size_bytes,
                transcript_text=result["text"],
                segments=result["segments"],
                known_duration=result.get("duration_seconds") or known_duration,
            )
            repo.upsert_analysis(analysis)
    except TranscriptionUnavailableError as exc:
        logger.error("Transcription unavailable for %s: %s", recording_id, exc)
        repo.upsert_transcription(
            {
                "recording_id": recording_id,
                "user_id": user_id,
                "status": "failed",
                "error_message": str(exc),
            }
        )
    except Exception as exc:
        logger.exception("Transcription failed for %s: %s", recording_id, exc)
        repo.upsert_transcription(
            {
                "recording_id": recording_id,
                "user_id": user_id,
                "status": "failed",
                "error_message": f"Transcription failed: {exc}",
            }
        )


@router.post(
    "/transcriptions/{recording_id}",
    response_model=TranscriptionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue speech-to-text transcription using faster-whisper",
)
async def start_transcription(
    recording_id: str,
    background_tasks: BackgroundTasks,
    payload: TranscriptionRequest | None = None,
    sync: bool = Query(default=False, description="Run synchronously instead of in background."),
    user: AuthenticatedUser = Depends(get_current_user),
    repo: RecordingsRepository = Depends(get_recordings_repo),
    storage: StorageService = Depends(get_storage_service),
    transcription_service: TranscriptionService = Depends(get_transcription_service),
    analysis_service: AnalysisService = Depends(get_analysis_service),
) -> TranscriptionResponse:
    row = repo.get_recording(recording_id, user.id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recording not found.",
        )

    req = payload or TranscriptionRequest()
    pending = repo.upsert_transcription(
        {
            "recording_id": recording_id,
            "user_id": user.id,
            "status": "processing",
            "error_message": None,
        }
    )

    job_kwargs = dict(
        recording_id=recording_id,
        user_id=user.id,
        storage_path=row["storage_path"],
        file_size_bytes=row["file_size_bytes"],
        known_duration=row.get("duration_seconds"),
        language=req.language,
        model_size=req.model_size,
        word_timestamps=req.word_timestamps,
        run_analysis=req.run_analysis,
        repo=repo,
        storage=storage,
        transcription_service=transcription_service,
        analysis_service=analysis_service,
    )

    if sync:
        _run_transcription_job(**job_kwargs)
        result = repo.get_transcription(recording_id, user.id)
        return TranscriptionResponse(**result)

    background_tasks.add_task(_run_transcription_job, **job_kwargs)
    return TranscriptionResponse(**pending)


@router.get(
    "/recordings/{recording_id}/transcription",
    response_model=TranscriptionResponse,
    summary="Retrieve transcription status, text, and timestamped segments",
)
async def get_transcription(
    recording_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: RecordingsRepository = Depends(get_recordings_repo),
) -> TranscriptionResponse:
    row = repo.get_recording(recording_id, user.id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recording not found.",
        )

    tr = repo.get_transcription(recording_id, user.id)
    if not tr:
        return TranscriptionResponse(
            recording_id=recording_id,
            status="pending",
            text=row.get("transcript", ""),
        )
    return TranscriptionResponse(**tr)


@router.get(
    "/recordings/{recording_id}/transcription/search",
    response_model=TranscriptSearchResponse,
    summary="Search transcript segments and return matching audio timestamps",
)
async def search_transcription(
    recording_id: str,
    q: str = Query(..., min_length=1, description="Phrase or word to locate"),
    user: AuthenticatedUser = Depends(get_current_user),
    repo: RecordingsRepository = Depends(get_recordings_repo),
    transcription_service: TranscriptionService = Depends(get_transcription_service),
) -> TranscriptSearchResponse:
    row = repo.get_recording(recording_id, user.id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recording not found.",
        )

    tr = repo.get_transcription(recording_id, user.id)
    segments = tr.get("segments", []) if tr else []
    matches = [
        TranscriptSearchMatch(**m)
        for m in transcription_service.search_segments(segments, q)
    ]
    return TranscriptSearchResponse(
        recording_id=recording_id,
        query=q,
        matches=matches,
        total_matches=len(matches),
    )
