from typing import Literal

from pydantic import BaseModel, Field


class PauseEvent(BaseModel):
    start: float
    end: float
    duration: float
    kind: Literal["silence", "transcript_gap"] = "silence"


class GroundedFinding(BaseModel):
    id: str
    category: str
    title: str
    time_range: str
    start: float
    end: float
    observed_value: str
    expected_range: str | None = None
    severity: Literal["priority", "moderate", "info"] = "moderate"
    detail: str
    exercise: str
    detection_method: str


class FeaturePoint(BaseModel):
    time: float
    value: float


class AudioMetadataSummary(BaseModel):
    duration_seconds: float
    sample_rate: int | None = None
    channels: int | None = None
    format: str | None = None
    file_size_bytes: int
    rms_energy: float | None = None
    peak_amplitude: float | None = None
    silence_ratio: float | None = None


class AnalysisMetrics(BaseModel):
    duration_seconds: float
    word_count: int = 0
    speaking_rate_wpm: float | None = None
    filler_count: int = 0
    filler_rate_per_min: float | None = None
    filler_words_found: dict[str, int] = Field(default_factory=dict)
    pause_count: int = 0
    long_pause_count: int = 0
    long_pauses_per_min: float | None = None
    avg_long_pause_seconds: float | None = None
    longest_pause_seconds: float | None = None
    pitch_mean_hz: float | None = None
    pitch_std_hz: float | None = None
    pitch_min_hz: float | None = None
    pitch_max_hz: float | None = None
    energy_mean: float | None = None
    energy_std: float | None = None
    silence_ratio: float | None = None


class AnalysisResponse(BaseModel):
    id: str
    recording_id: str
    status: Literal["pending", "processing", "completed", "failed"]
    pipeline_version: str
    metadata: AudioMetadataSummary
    metrics: AnalysisMetrics
    pauses: list[PauseEvent] = Field(default_factory=list)
    findings: list[GroundedFinding] = Field(default_factory=list)
    waveform_peaks: list[float] = Field(default_factory=list)
    energy_contour: list[FeaturePoint] = Field(default_factory=list)
    rate_contour: list[FeaturePoint] = Field(default_factory=list)
    pitch_contour: list[FeaturePoint] = Field(default_factory=list)
    error_message: str | None = None
    created_at: str | None = None
    completed_at: str | None = None
