import io
import logging
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import HTTPException, status

from app.core.config import settings
from app.utils.audio_utils import validate_magic_bytes

logger = logging.getLogger(__name__)


@dataclass
class DecodedAudioInfo:
    duration_seconds: float
    sample_rate: int | None
    channels: int | None
    format_name: str
    rms_energy: float | None = None
    peak_amplitude: float | None = None
    silence_ratio: float | None = None
    waveform_peaks: list[float] = field(default_factory=list)
    energy_contour: list[dict[str, float]] = field(default_factory=list)
    pitch_contour: list[dict[str, float]] = field(default_factory=list)
    silence_pauses: list[dict[str, float | str]] = field(default_factory=list)
    pitch_mean_hz: float | None = None
    pitch_std_hz: float | None = None
    pitch_min_hz: float | None = None
    pitch_max_hz: float | None = None
    energy_std: float | None = None


class AudioService:
    """Validates uploaded audio and extracts real signal metadata & acoustic contours."""

    def validate_upload(
        self,
        *,
        filename: str,
        content_type: str | None,
        data: bytes,
    ) -> str:
        if not filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is missing a filename.",
            )

        ext = Path(filename).suffix.lower()
        allowed = {e.lower() for e in settings.allowed_audio_extensions}
        if ext not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported audio format '{ext}'. Allowed formats: {', '.join(sorted(allowed))}.",
            )

        if not data or len(data) < 16:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded audio file is empty or corrupted.",
            )

        if len(data) > settings.max_upload_size_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
            )

        if not validate_magic_bytes(data[:32], ext):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File content does not match a valid {ext} audio file.",
            )

        return ext

    def inspect_bytes(self, data: bytes, extension: str) -> DecodedAudioInfo:
        """Decode audio from bytes if supported by libsndfile/wave and extract real features."""
        ext = extension.lower()
        samples: np.ndarray | None = None
        sr: int | None = None
        channels: int | None = None
        format_name = ext.lstrip(".").upper()

        try:
            with sf.SoundFile(io.BytesIO(data)) as snd:
                sr = int(snd.samplerate)
                channels = int(snd.channels)
                format_name = snd.format or format_name
                if len(snd) == 0:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Uploaded audio file contains no audio frames.",
                    )
                samples = snd.read(dtype="float32", always_2d=True)
        except HTTPException:
            raise
        except Exception as exc:
            if ext == ".wav":
                samples, sr, channels = self._read_wav_fallback(data, exc)
            else:
                logger.info("Could not decode %s natively via soundfile (%s); metadata will be partial.", ext, exc)

        if samples is None or sr is None or sr <= 0:
            # Non-PCM formats like M4A/WebM/MP3 may need ffmpeg/PyAV for full PCM decoding
            return DecodedAudioInfo(
                duration_seconds=0.0,
                sample_rate=None,
                channels=None,
                format_name=format_name,
            )

        mono = samples.mean(axis=1) if samples.ndim == 2 else samples.astype(np.float32)
        duration = float(len(mono) / sr)

        return self._compute_features(
            mono=mono,
            sr=sr,
            channels=channels or 1,
            duration=duration,
            format_name=format_name,
        )

    def inspect_file(self, path: Path) -> DecodedAudioInfo:
        return self.inspect_bytes(path.read_bytes(), path.suffix)

    def _read_wav_fallback(
        self, data: bytes, original_exc: Exception
    ) -> tuple[np.ndarray, int, int]:
        try:
            with wave.open(io.BytesIO(data), "rb") as wf:
                sr = wf.getframerate()
                channels = wf.getnchannels()
                sample_width = wf.getsampwidth()
                raw = wf.readframes(wf.getnframes())
                if not raw:
                    raise ValueError("Empty WAV frames")
                if sample_width == 2:
                    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                elif sample_width == 1:
                    arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
                elif sample_width == 4:
                    arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
                else:
                    raise ValueError(f"Unsupported sample width: {sample_width}")
                if channels > 1:
                    arr = arr.reshape(-1, channels)
                else:
                    arr = arr.reshape(-1, 1)
                return arr, sr, channels
        except Exception as fallback_exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded WAV file appears to be invalid or corrupted.",
            ) from (fallback_exc or original_exc)

    def _compute_features(
        self,
        *,
        mono: np.ndarray,
        sr: int,
        channels: int,
        duration: float,
        format_name: str,
    ) -> DecodedAudioInfo:
        if len(mono) == 0:
            return DecodedAudioInfo(
                duration_seconds=0.0,
                sample_rate=sr,
                channels=channels,
                format_name=format_name,
            )

        peak = float(np.max(np.abs(mono)))
        rms = float(np.sqrt(np.mean(np.square(mono))))

        waveform_peaks = self._extract_waveform_peaks(mono, num_bars=120)
        energy_contour, energy_std, silence_ratio, silence_pauses = self._extract_energy_and_pauses(
            mono, sr
        )
        pitch_contour, pitch_stats = self._extract_pitch_contour(mono, sr)

        return DecodedAudioInfo(
            duration_seconds=round(duration, 3),
            sample_rate=sr,
            channels=channels,
            format_name=format_name,
            rms_energy=round(rms, 5),
            peak_amplitude=round(peak, 5),
            silence_ratio=round(silence_ratio, 4),
            waveform_peaks=waveform_peaks,
            energy_contour=energy_contour,
            pitch_contour=pitch_contour,
            silence_pauses=silence_pauses,
            pitch_mean_hz=pitch_stats.get("mean"),
            pitch_std_hz=pitch_stats.get("std"),
            pitch_min_hz=pitch_stats.get("min"),
            pitch_max_hz=pitch_stats.get("max"),
            energy_std=round(energy_std, 5),
        )

    def _extract_waveform_peaks(self, mono: np.ndarray, num_bars: int = 120) -> list[float]:
        n = len(mono)
        if n == 0:
            return []
        bars = min(num_bars, n)
        chunks = np.array_split(np.abs(mono), bars)
        peaks = [float(np.max(chunk)) if len(chunk) > 0 else 0.0 for chunk in chunks]
        max_peak = max(peaks) if peaks else 0.0
        if max_peak <= 1e-8:
            return [0.0 for _ in peaks]
        return [round(p / max_peak, 4) for p in peaks]

    def _extract_energy_and_pauses(
        self, mono: np.ndarray, sr: int
    ) -> tuple[list[dict[str, float]], float, float, list[dict[str, float | str]]]:
        frame_sec = 0.05  # 50ms frames
        frame_len = max(1, int(sr * frame_sec))
        total_frames = max(1, len(mono) // frame_len)
        trimmed = mono[: total_frames * frame_len].reshape(total_frames, frame_len)
        rms_frames = np.sqrt(np.mean(np.square(trimmed), axis=1))

        energy_std = float(np.std(rms_frames)) if len(rms_frames) else 0.0
        global_rms = float(np.mean(rms_frames)) if len(rms_frames) else 0.0
        # Adaptive silence threshold capped sensibly for quiet and loud recordings
        threshold = max(0.008, global_rms * 0.22)

        silent_mask = rms_frames < threshold
        silence_ratio = float(np.mean(silent_mask)) if len(silent_mask) else 0.0

        # Detect contiguous silent regions >= 0.35s
        pauses: list[dict[str, float | str]] = []
        in_silence = False
        start_idx = 0
        for idx, is_silent in enumerate(silent_mask):
            if is_silent and not in_silence:
                in_silence = True
                start_idx = idx
            elif not is_silent and in_silence:
                in_silence = False
                dur = (idx - start_idx) * frame_sec
                if dur >= 0.35:
                    pauses.append(
                        {
                            "start": round(start_idx * frame_sec, 2),
                            "end": round(idx * frame_sec, 2),
                            "duration": round(dur, 2),
                            "kind": "silence",
                        }
                    )
        if in_silence:
            dur = (len(silent_mask) - start_idx) * frame_sec
            if dur >= 0.35:
                pauses.append(
                    {
                        "start": round(start_idx * frame_sec, 2),
                        "end": round(len(silent_mask) * frame_sec, 2),
                        "duration": round(dur, 2),
                        "kind": "silence",
                    }
                )

        # Downsample energy contour to at most 80 points for UI rendering
        step = max(1, total_frames // 80)
        contour = [
            {
                "time": round(i * frame_sec, 2),
                "value": round(float(rms_frames[i]), 5),
            }
            for i in range(0, total_frames, step)
        ]

        return contour, energy_std, silence_ratio, pauses

    def _extract_pitch_contour(
        self, mono: np.ndarray, sr: int
    ) -> tuple[list[dict[str, float]], dict[str, float]]:
        """Estimate fundamental frequency (F0) contour via frame autocorrelation."""
        if sr < 4000 or len(mono) < sr // 4:
            return [], {}

        hop_sec = 0.2
        win_sec = 0.05
        win_len = int(sr * win_sec)
        hop_len = max(1, int(sr * hop_sec))
        min_f0, max_f0 = 75.0, 420.0
        min_lag = max(1, int(sr / max_f0))
        max_lag = min(win_len - 1, int(sr / min_f0))

        contour: list[dict[str, float]] = []
        values: list[float] = []
        energy_floor = max(0.01, float(np.sqrt(np.mean(np.square(mono)))) * 0.35)

        indices = list(range(0, max(1, len(mono) - win_len), hop_len))
        # Cap computation to ~100 frames for fast processing
        if len(indices) > 100:
            stride = max(1, len(indices) // 100)
            indices = indices[::stride]

        for idx in indices:
            frame = mono[idx : idx + win_len]
            if len(frame) < win_len:
                continue
            frame_rms = float(np.sqrt(np.mean(np.square(frame))))
            if frame_rms < energy_floor:
                continue

            centered = frame - np.mean(frame)
            corr = np.correlate(centered, centered, mode="full")[win_len - 1 :]
            if corr[0] <= 1e-8 or max_lag <= min_lag:
                continue
            segment = corr[min_lag:max_lag]
            peak_offset = int(np.argmax(segment))
            peak_strength = float(segment[peak_offset] / corr[0])
            if peak_strength < 0.45:
                continue

            lag = min_lag + peak_offset
            f0 = float(sr / lag)
            if min_f0 <= f0 <= max_f0:
                values.append(f0)
                contour.append({"time": round(idx / sr, 2), "value": round(f0, 1)})

        if not values:
            return [], {}

        arr = np.array(values, dtype=np.float32)
        stats = {
            "mean": round(float(np.mean(arr)), 1),
            "std": round(float(np.std(arr)), 1),
            "min": round(float(np.min(arr)), 1),
            "max": round(float(np.max(arr)), 1),
        }
        return contour, stats
