import logging
from pathlib import Path
from uuid import uuid4

from app.core.config import settings
from app.utils.audio_utils import sanitize_filename

logger = logging.getLogger(__name__)


class StorageService:
    """Secure local disk storage service scoped by user ID and recording UUID."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = (base_dir or settings.storage_path).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, relative_path: str) -> Path:
        target = (self.base_dir / relative_path).resolve()
        if not str(target).startswith(str(self.base_dir)):
            raise ValueError("Resolved storage path escapes the storage root.")
        return target

    def save_audio(
        self,
        *,
        user_id: str,
        recording_id: str,
        original_filename: str,
        data: bytes,
    ) -> str:
        safe_user = sanitize_filename(user_id).replace(".", "_") or "user"
        safe_name = sanitize_filename(original_filename)
        ext = Path(safe_name).suffix.lower() or ".wav"
        stored_name = f"{recording_id}_{uuid4().hex[:8]}{ext}"
        rel_path = f"{safe_user}/{stored_name}"
        full_path = self._safe_resolve(rel_path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_bytes(data)
        return rel_path

    def get_audio_path(self, relative_path: str) -> Path:
        full_path = self._safe_resolve(relative_path)
        if not full_path.is_file():
            raise FileNotFoundError(f"Stored audio file not found: {relative_path}")
        return full_path

    def delete_audio(self, relative_path: str) -> bool:
        try:
            full_path = self._safe_resolve(relative_path)
            if full_path.is_file():
                full_path.unlink()
                return True
        except Exception as exc:
            logger.warning("Failed to delete audio file %s: %s", relative_path, exc)
        return False
