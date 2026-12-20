from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class UploadRecordingResponse(BaseModel):
    id: str
    title: str
    filename: str
    content_type: str
    file_size_bytes: int
    duration_seconds: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    upload_status: str
    created_at: str
    audio_url: str
    message: str = "Audio uploaded and validated successfully."


class RecordingSummary(BaseModel):
    id: str
    user_id: str
    title: str
    filename: str
    content_type: str
    file_size_bytes: int
    duration_seconds: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    upload_status: str
    transcription_status: str = "pending"
    analysis_status: str = "pending"
    language: str | None = None
    word_count: int | None = None
    speaking_rate_wpm: float | None = None
    created_at: str
    updated_at: str
    audio_url: str
    is_reference: bool = False


class RecordingDetail(RecordingSummary):
    transcript: str = ""
    waveform_peaks: list[float] = Field(default_factory=list)


class RecordingListResponse(BaseModel):
    items: list[RecordingSummary]
    total: int


class RecordingUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    transcript: str | None = None
    is_reference: bool | None = None


class DeleteRecordingResponse(BaseModel):
    id: str
    deleted: bool = True
    message: str = "Recording deleted successfully."


class DashboardMetricsResponse(BaseModel):
    total_recordings: int
    completed_transcriptions: int
    completed_analyses: int
    latest_wpm: float | None = None
    latest_filler_rate: float | None = None
    latest_recording_title: str | None = None
    pace_history: list[dict] = Field(default_factory=list)
    pause_frequency_history: list[dict] = Field(default_factory=list)
    pause_duration_history: list[dict] = Field(default_factory=list)
