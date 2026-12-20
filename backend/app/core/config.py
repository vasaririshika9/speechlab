from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "SpeechLab API"
    app_version: str = "1.0.0"
    environment: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"

    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
        ]
    )

    # Storage & upload limits
    storage_dir: str = str(BACKEND_DIR / "data" / "storage")
    sqlite_db_path: str = str(BACKEND_DIR / "data" / "speechlab.db")
    max_upload_size_mb: int = 50
    allowed_audio_extensions: list[str] = Field(
        default_factory=lambda: [".wav", ".mp3", ".m4a", ".flac", ".ogg", ".webm"]
    )

    # Supabase integration (optional — falls back cleanly to local SQLite/disk)
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_storage_bucket: str = "recordings"

    # Auth behavior: when false in local dev without Supabase, anonymous requests
    # receive a scoped local demo user id so local workflows still function.
    # In production, set REQUIRE_AUTH=true.
    require_auth: bool = False

    # Transcription (faster-whisper)
    whisper_model_size: str = "base"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    whisper_beam_size: int = 5
    whisper_vad_filter: bool = True

    # Storage mode selector
    persistence_mode: Literal["auto", "supabase", "sqlite"] = "auto"

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def storage_path(self) -> Path:
        path = Path(self.storage_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def db_path(self) -> Path:
        path = Path(self.sqlite_db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def supabase_enabled(self) -> bool:
        if self.persistence_mode == "sqlite":
            return False
        return bool(
            self.supabase_url.strip()
            and self.supabase_service_role_key.strip()
            and self.supabase_url.strip().startswith("http")
        )

    @property
    def normalized_supabase_url(self) -> str:
        return self.supabase_url.strip().rstrip("/")


settings = Settings()
