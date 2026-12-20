import io
import math
import struct
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import deps
from app.core.config import settings
from app.main import app
from app.repositories.sqlite_repo import SQLiteRecordingsRepository
from app.services.storage_service import StorageService


def make_test_wav_bytes(
    duration_sec: float = 2.0,
    sample_rate: int = 16000,
    frequency_hz: float = 180.0,
    include_pause: bool = False,
) -> bytes:
    """Generate a valid mono 16-bit PCM WAV byte buffer for tests."""
    num_samples = int(sample_rate * duration_sec)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            t = i / sample_rate
            if include_pause and 0.6 <= t <= 1.6:
                sample = 0
            else:
                sample = int(0.4 * 32767 * math.sin(2.0 * math.pi * frequency_hz * t))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path: Path):
    test_db = tmp_path / "test_speechlab.db"
    test_storage = tmp_path / "storage"
    test_repo = SQLiteRecordingsRepository(db_path=test_db)
    test_storage_svc = StorageService(base_dir=test_storage)

    app.dependency_overrides[deps.get_recordings_repo] = lambda: test_repo
    app.dependency_overrides[deps.get_storage_service] = lambda: test_storage_svc

    orig_require_auth = settings.require_auth
    settings.require_auth = False

    with TestClient(app) as tc:
        yield tc

    settings.require_auth = orig_require_auth
    app.dependency_overrides.clear()


@pytest.fixture()
def sample_wav_bytes() -> bytes:
    return make_test_wav_bytes(duration_sec=2.5, include_pause=True)
