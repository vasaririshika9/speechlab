from abc import ABC, abstractmethod
from typing import Any


class RecordingsRepository(ABC):
    """Abstract persistence interface for recordings, transcriptions, and analyses."""

    @abstractmethod
    def create_recording(self, data: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def list_recordings(self, user_id: str) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def get_recording(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    def update_recording(
        self, recording_id: str, user_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    def delete_recording(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    def upsert_transcription(self, data: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def get_transcription(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    def upsert_analysis(self, data: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def get_analysis(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    def get_dashboard_data(self, user_id: str) -> dict[str, Any]:
        raise NotImplementedError
