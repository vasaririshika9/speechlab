import logging
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.utils.audio_utils import format_time_range

logger = logging.getLogger(__name__)


class TranscriptionUnavailableError(RuntimeError):
    """Raised when faster-whisper is not installed or fails to initialize."""


class TranscriptionService:
    """Real speech-to-text transcription powered by faster-whisper."""

    def __init__(self) -> None:
        self._model_cache: dict[str, Any] = {}

    @property
    def is_available(self) -> bool:
        try:
            import faster_whisper  # noqa: F401
            return True
        except ImportError:
            return False

    def _get_model(self, model_size: str) -> Any:
        if model_size in self._model_cache:
            return self._model_cache[model_size]

        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise TranscriptionUnavailableError(
                "faster-whisper is not installed in the backend environment. "
                "Install it with: pip install faster-whisper"
            ) from exc

        logger.info(
            "Loading faster-whisper model '%s' (device=%s, compute_type=%s)",
            model_size,
            settings.whisper_device,
            settings.whisper_compute_type,
        )
        model = WhisperModel(
            model_size,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
        )
        self._model_cache[model_size] = model
        return model

    def transcribe_file(
        self,
        audio_path: Path,
        *,
        language: str | None = None,
        model_size: str | None = None,
        word_timestamps: bool = True,
    ) -> dict[str, Any]:
        selected_model = model_size or settings.whisper_model_size
        model = self._get_model(selected_model)

        segments_iter, info = model.transcribe(
            str(audio_path),
            language=language or None,
            beam_size=settings.whisper_beam_size,
            word_timestamps=word_timestamps,
            vad_filter=settings.whisper_vad_filter,
        )

        segments: list[dict[str, Any]] = []
        full_text_parts: list[str] = []
        total_words = 0

        for idx, seg in enumerate(segments_iter):
            words: list[dict[str, Any]] = []
            if getattr(seg, "words", None):
                for w in seg.words:
                    word_text = (w.word or "").strip()
                    if not word_text:
                        continue
                    words.append(
                        {
                            "word": word_text,
                            "start": round(float(w.start), 3),
                            "end": round(float(w.end), 3),
                            "probability": (
                                round(float(w.probability), 4)
                                if getattr(w, "probability", None) is not None
                                else None
                            ),
                        }
                    )

            seg_text = (seg.text or "").strip()
            if seg_text:
                full_text_parts.append(seg_text)
                total_words += len(words) if words else len(seg_text.split())

            segments.append(
                {
                    "id": idx,
                    "start": round(float(seg.start), 3),
                    "end": round(float(seg.end), 3),
                    "text": seg_text,
                    "words": words,
                    "avg_logprob": (
                        round(float(seg.avg_logprob), 4)
                        if getattr(seg, "avg_logprob", None) is not None
                        else None
                    ),
                    "no_speech_prob": (
                        round(float(seg.no_speech_prob), 4)
                        if getattr(seg, "no_speech_prob", None) is not None
                        else None
                    ),
                }
            )

        full_text = " ".join(full_text_parts).strip()
        return {
            "status": "completed",
            "language": getattr(info, "language", None),
            "language_probability": (
                round(float(info.language_probability), 4)
                if getattr(info, "language_probability", None) is not None
                else None
            ),
            "model_name": selected_model,
            "duration_seconds": (
                round(float(info.duration), 3)
                if getattr(info, "duration", None) is not None
                else None
            ),
            "text": full_text,
            "word_count": total_words,
            "segments": segments,
            "error_message": None,
        }

    def search_segments(
        self, segments: list[dict[str, Any]], query: str
    ) -> list[dict[str, Any]]:
        needle = query.strip().lower()
        if not needle:
            return []
        matches: list[dict[str, Any]] = []
        for seg in segments:
            text = str(seg.get("text", ""))
            if needle in text.lower():
                start = float(seg.get("start", 0.0))
                end = float(seg.get("end", start))
                matches.append(
                    {
                        "segment_id": int(seg.get("id", len(matches))),
                        "text": text,
                        "start": start,
                        "end": end,
                        "time_range": format_time_range(start, end),
                    }
                )
        return matches
