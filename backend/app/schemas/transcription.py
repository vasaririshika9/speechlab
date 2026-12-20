from typing import Literal

from pydantic import BaseModel, Field


class WordTimestamp(BaseModel):
    word: str
    start: float
    end: float
    probability: float | None = None


class TranscriptSegment(BaseModel):
    id: int
    start: float
    end: float
    text: str
    words: list[WordTimestamp] = Field(default_factory=list)
    avg_logprob: float | None = None
    no_speech_prob: float | None = None


class TranscriptionRequest(BaseModel):
    language: str | None = Field(
        default=None,
        description="Optional ISO-639-1 language code (e.g. 'en'). Omit for auto-detection.",
    )
    model_size: str | None = None
    word_timestamps: bool = True
    run_analysis: bool = True


class TranscriptionResponse(BaseModel):
    recording_id: str
    status: Literal["pending", "processing", "completed", "failed"]
    language: str | None = None
    language_probability: float | None = None
    model_name: str | None = None
    duration_seconds: float | None = None
    text: str = ""
    word_count: int = 0
    segments: list[TranscriptSegment] = Field(default_factory=list)
    error_message: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class TranscriptSearchMatch(BaseModel):
    segment_id: int
    text: str
    start: float
    end: float
    time_range: str


class TranscriptSearchResponse(BaseModel):
    recording_id: str
    query: str
    matches: list[TranscriptSearchMatch]
    total_matches: int
