import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.services.audio_service import AudioService, DecodedAudioInfo
from app.utils.audio_utils import format_time_range

PIPELINE_VERSION = "speechlab-acoustic-1.0"
LONG_PAUSE_THRESHOLD_SEC = 0.75

SINGLE_FILLERS = {"um", "uh", "er", "ah", "hmm", "like", "basically", "actually"}
MULTI_FILLERS = ("you know", "sort of", "kind of", "i mean")


class AnalysisService:
    """Computes real acoustic & transcript metrics with temporally grounded findings."""

    def __init__(self, audio_service: AudioService | None = None) -> None:
        self.audio_service = audio_service or AudioService()

    def analyze(
        self,
        *,
        recording_id: str,
        user_id: str,
        audio_path: Path,
        file_size_bytes: int,
        transcript_text: str = "",
        segments: list[dict[str, Any]] | None = None,
        known_duration: float | None = None,
    ) -> dict[str, Any]:
        decoded: DecodedAudioInfo = self.audio_service.inspect_file(audio_path)
        duration = decoded.duration_seconds or known_duration or 0.0
        if segments and duration <= 0.0:
            duration = max((float(s.get("end", 0.0)) for s in segments), default=0.0)

        clean_text = transcript_text.strip()
        words = re.findall(r"[a-zA-Z']+", clean_text)
        word_count = len(words)

        duration_min = duration / 60.0 if duration > 0 else 0.0
        speaking_rate_wpm = (
            round(word_count / duration_min, 1)
            if duration_min > 0 and word_count > 0
            else None
        )

        filler_counts = self._count_fillers(clean_text)
        filler_total = sum(filler_counts.values())
        filler_rate_per_min = (
            round(filler_total / duration_min, 2)
            if duration_min > 0 and clean_text
            else None
        )

        pauses = self._merge_pauses(decoded.silence_pauses, segments or [])
        long_pauses = [p for p in pauses if float(p["duration"]) >= LONG_PAUSE_THRESHOLD_SEC]
        long_pause_count = len(long_pauses)
        long_pauses_per_min = (
            round(long_pause_count / duration_min, 2) if duration_min > 0 else None
        )
        avg_long_pause = (
            round(
                sum(float(p["duration"]) for p in long_pauses) / long_pause_count, 2
            )
            if long_pause_count > 0
            else 0.0
        )
        longest_pause = (
            round(max(float(p["duration"]) for p in pauses), 2) if pauses else 0.0
        )

        rate_contour = self._compute_rate_contour(segments or [])
        findings = self._build_grounded_findings(
            duration=duration,
            speaking_rate_wpm=speaking_rate_wpm,
            filler_total=filler_total,
            filler_counts=filler_counts,
            filler_rate_per_min=filler_rate_per_min,
            long_pauses=long_pauses,
            long_pauses_per_min=long_pauses_per_min,
            longest_pause=longest_pause,
            pitch_std_hz=decoded.pitch_std_hz,
            segments=segments or [],
        )

        now = datetime.now(timezone.utc).isoformat()
        return {
            "id": str(uuid4()),
            "recording_id": recording_id,
            "user_id": user_id,
            "status": "completed",
            "pipeline_version": PIPELINE_VERSION,
            "metadata": {
                "duration_seconds": round(duration, 3),
                "sample_rate": decoded.sample_rate,
                "channels": decoded.channels,
                "format": decoded.format_name,
                "file_size_bytes": file_size_bytes,
                "rms_energy": decoded.rms_energy,
                "peak_amplitude": decoded.peak_amplitude,
                "silence_ratio": decoded.silence_ratio,
            },
            "metrics": {
                "duration_seconds": round(duration, 3),
                "word_count": word_count,
                "speaking_rate_wpm": speaking_rate_wpm,
                "filler_count": filler_total,
                "filler_rate_per_min": filler_rate_per_min,
                "filler_words_found": filler_counts,
                "pause_count": len(pauses),
                "long_pause_count": long_pause_count,
                "long_pauses_per_min": long_pauses_per_min,
                "avg_long_pause_seconds": avg_long_pause,
                "longest_pause_seconds": longest_pause,
                "pitch_mean_hz": decoded.pitch_mean_hz,
                "pitch_std_hz": decoded.pitch_std_hz,
                "pitch_min_hz": decoded.pitch_min_hz,
                "pitch_max_hz": decoded.pitch_max_hz,
                "energy_mean": decoded.rms_energy,
                "energy_std": decoded.energy_std,
                "silence_ratio": decoded.silence_ratio,
            },
            "pauses": pauses,
            "findings": findings,
            "waveform_peaks": decoded.waveform_peaks,
            "energy_contour": decoded.energy_contour,
            "rate_contour": rate_contour,
            "pitch_contour": decoded.pitch_contour,
            "error_message": None,
            "created_at": now,
            "completed_at": now,
        }

    def _count_fillers(self, text: str) -> dict[str, int]:
        if not text:
            return {}
        lowered = text.lower()
        counts: dict[str, int] = {}

        for phrase in MULTI_FILLERS:
            matches = len(re.findall(rf"\b{re.escape(phrase)}\b", lowered))
            if matches:
                counts[phrase] = matches

        tokens = re.findall(r"[a-z']+", lowered)
        for token in tokens:
            if token in SINGLE_FILLERS:
                counts[token] = counts.get(token, 0) + 1
        return counts

    def _merge_pauses(
        self,
        silence_pauses: list[dict[str, Any]],
        segments: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        if silence_pauses:
            return sorted(silence_pauses, key=lambda p: float(p["start"]))

        # If audio couldn't be decoded as PCM, infer pauses from word/segment gaps
        gaps: list[dict[str, Any]] = []
        all_words = [w for seg in segments for w in seg.get("words", [])]
        if len(all_words) >= 2:
            for prev, curr in zip(all_words, all_words[1:]):
                gap = float(curr["start"]) - float(prev["end"])
                if gap >= 0.4:
                    gaps.append(
                        {
                            "start": round(float(prev["end"]), 2),
                            "end": round(float(curr["start"]), 2),
                            "duration": round(gap, 2),
                            "kind": "transcript_gap",
                        }
                    )
        elif len(segments) >= 2:
            for prev, curr in zip(segments, segments[1:]):
                gap = float(curr["start"]) - float(prev["end"])
                if gap >= 0.5:
                    gaps.append(
                        {
                            "start": round(float(prev["end"]), 2),
                            "end": round(float(curr["start"]), 2),
                            "duration": round(gap, 2),
                            "kind": "transcript_gap",
                        }
                    )
        return gaps

    def _compute_rate_contour(
        self, segments: list[dict[str, Any]]
    ) -> list[dict[str, float]]:
        contour: list[dict[str, float]] = []
        for seg in segments:
            start = float(seg.get("start", 0.0))
            end = float(seg.get("end", start))
            dur = end - start
            text = str(seg.get("text", "")).strip()
            words = seg.get("words") or text.split()
            if dur >= 0.5 and len(words) > 0:
                wpm = (len(words) / dur) * 60.0
                contour.append(
                    {
                        "time": round((start + end) / 2.0, 2),
                        "value": round(wpm, 1),
                    }
                )
        return contour

    def _build_grounded_findings(
        self,
        *,
        duration: float,
        speaking_rate_wpm: float | None,
        filler_total: int,
        filler_counts: dict[str, int],
        filler_rate_per_min: float | None,
        long_pauses: list[dict[str, Any]],
        long_pauses_per_min: float | None,
        longest_pause: float,
        pitch_std_hz: float | None,
        segments: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        findings: list[dict[str, Any]] = []

        if long_pauses:
            longest = max(long_pauses, key=lambda p: float(p["duration"]))
            start = float(longest["start"])
            end = float(longest["end"])
            severity = (
                "priority"
                if (longest_pause >= 2.5 or (long_pauses_per_min or 0) >= 3.0)
                else "moderate"
            )
            findings.append(
                {
                    "id": str(uuid4()),
                    "category": "Pauses & phrasing",
                    "title": "Long pause detected in recording",
                    "time_range": format_time_range(start, end),
                    "start": start,
                    "end": end,
                    "observed_value": (
                        f"{len(long_pauses)} long pause(s) · longest {longest_pause:.2f}s"
                        + (
                            f" · {long_pauses_per_min:.1f}/min"
                            if long_pauses_per_min is not None
                            else ""
                        )
                    ),
                    "expected_range": "0.3–1.2s intentional pauses",
                    "severity": severity,
                    "detail": (
                        f"Detected a pause lasting {longest['duration']:.2f}s at "
                        f"{format_time_range(start, end)}. Long pauses can be effective for emphasis "
                        "or breathing; replay this segment to verify whether it was intentional."
                    ),
                    "exercise": (
                        "Replay the marked gap with its surrounding phrase. Practice taking one steady "
                        "breath and resuming promptly on the next key idea."
                    ),
                    "detection_method": PIPELINE_VERSION,
                }
            )

        if speaking_rate_wpm is not None:
            if speaking_rate_wpm > 185 or speaking_rate_wpm < 95:
                is_fast = speaking_rate_wpm > 185
                seg_start = float(segments[0]["start"]) if segments else 0.0
                seg_end = float(segments[-1]["end"]) if segments else duration
                findings.append(
                    {
                        "id": str(uuid4()),
                        "category": "Pacing & flow",
                        "title": (
                            "Overall pace is faster than typical"
                            if is_fast
                            else "Overall pace is slower than typical"
                        ),
                        "time_range": format_time_range(seg_start, seg_end),
                        "start": seg_start,
                        "end": seg_end,
                        "observed_value": f"{speaking_rate_wpm:.1f} WPM",
                        "expected_range": "120–170 WPM",
                        "severity": (
                            "priority"
                            if speaking_rate_wpm > 200 or speaking_rate_wpm < 85
                            else "moderate"
                        ),
                        "detail": (
                            f"Measured speaking rate across this take is {speaking_rate_wpm:.1f} words "
                            "per minute, outside the typical 120–170 WPM conversational range."
                        ),
                        "exercise": (
                            "Re-record a 30-second excerpt aiming for clear articulation and a brief "
                            "pause at every sentence boundary."
                            if is_fast
                            else "Re-record the excerpt while connecting short clauses smoothly and reducing "
                            "unnecessary hesitation between ideas."
                        ),
                        "detection_method": PIPELINE_VERSION,
                    }
                )

        if filler_total > 0:
            summary = ", ".join(
                f"'{k}' ×{v}"
                for k, v in sorted(filler_counts.items(), key=lambda item: -item[1])[:4]
            )
            first_match_start, first_match_end = 0.0, min(duration, 5.0)
            for seg in segments:
                seg_low = str(seg.get("text", "")).lower()
                if any(f in seg_low for f in filler_counts):
                    first_match_start = float(seg.get("start", 0.0))
                    first_match_end = float(seg.get("end", first_match_start + 2.0))
                    break
            findings.append(
                {
                    "id": str(uuid4()),
                    "category": "Verbal clarity",
                    "title": f"{filler_total} filler word(s) observed in transcript",
                    "time_range": format_time_range(first_match_start, first_match_end),
                    "start": first_match_start,
                    "end": first_match_end,
                    "observed_value": (
                        f"{summary}"
                        + (
                            f" · {filler_rate_per_min:.1f}/min"
                            if filler_rate_per_min is not None
                            else ""
                        )
                    ),
                    "expected_range": "< 2.0 fillers/min",
                    "severity": (
                        "priority"
                        if (filler_total >= 6 or (filler_rate_per_min or 0) >= 5.0)
                        else "moderate"
                    ),
                    "detail": (
                        "Filler words were detected in the transcription output. Replacing them with "
                        "silent pauses can make transitions sound more deliberate."
                    ),
                    "exercise": (
                        "Replay the highlighted segment and practice substituting each filler word "
                        "with a clean half-second silence."
                    ),
                    "detection_method": PIPELINE_VERSION,
                }
            )

        if pitch_std_hz is not None and pitch_std_hz < 18.0 and duration >= 5.0:
            findings.append(
                {
                    "id": str(uuid4()),
                    "category": "Pitch & emphasis",
                    "title": "Narrow pitch variation detected",
                    "time_range": format_time_range(0.0, min(duration, 15.0)),
                    "start": 0.0,
                    "end": round(min(duration, 15.0), 2),
                    "observed_value": f"Pitch std dev: {pitch_std_hz:.1f} Hz",
                    "expected_range": "20–60 Hz (speaker-dependent)",
                    "severity": "info",
                    "detail": (
                        "Fundamental frequency (F0) variation across voiced frames is relatively narrow. "
                        "This is an acoustic observation, not a judgement of expressiveness."
                    ),
                    "exercise": (
                        "Read one sentence aloud while intentionally stressing the key verb or number "
                        "with a slight rise in pitch."
                    ),
                    "detection_method": PIPELINE_VERSION,
                }
            )

        return findings
