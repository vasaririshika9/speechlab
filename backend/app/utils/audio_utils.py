import re
from pathlib import Path
from typing import Final

MIME_BY_EXTENSION: Final[dict[str, str]] = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".webm": "audio/webm",
}

ALLOWED_MIME_PREFIXES: Final[tuple[str, ...]] = (
    "audio/",
    "video/webm",
    "application/octet-stream",
)


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from an uploaded filename."""
    base = Path(filename).name
    stem = Path(base).stem
    ext = Path(base).suffix.lower()
    safe_stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", stem).strip("._-")
    if not safe_stem:
        safe_stem = "recording"
    return f"{safe_stem[:80]}{ext}"


def format_timestamp(seconds: float) -> str:
    """Format seconds into MM:SS."""
    if seconds < 0:
        seconds = 0.0
    total = int(round(seconds))
    minutes, secs = divmod(total, 60)
    return f"{minutes}:{secs:02d}"


def format_time_range(start: float, end: float) -> str:
    return f"{format_timestamp(start)}–{format_timestamp(end)}"


def guess_audio_media_type(filename: str, fallback: str = "application/octet-stream") -> str:
    ext = Path(filename).suffix.lower()
    return MIME_BY_EXTENSION.get(ext, fallback)


def validate_magic_bytes(header: bytes, extension: str) -> bool:
    """Verify lightweight magic-byte signatures for common audio container formats."""
    if len(header) < 4:
        return False

    ext = extension.lower()
    if ext == ".wav":
        return header[:4] == b"RIFF" and len(header) >= 12 and header[8:12] == b"WAVE"
    if ext == ".flac":
        return header[:4] == b"fLaC"
    if ext == ".ogg":
        return header[:4] == b"OggS"
    if ext == ".mp3":
        if header[:3] == b"ID3":
            return True
        return header[0] == 0xFF and (header[1] & 0xE0) == 0xE0
    if ext == ".m4a":
        return len(header) >= 8 and header[4:8] == b"ftyp"
    if ext == ".webm":
        return header[:4] == b"\x1a\x45\xdf\xa3"
    return False
