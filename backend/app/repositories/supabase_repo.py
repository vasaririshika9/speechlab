import logging
from typing import Any

import httpx

from app.core.config import settings
from app.repositories.base import RecordingsRepository
from app.repositories.sqlite_repo import SQLiteRecordingsRepository

logger = logging.getLogger(__name__)


class SupabaseRestRepository(RecordingsRepository):
    """
    Lightweight Supabase PostgREST repository using the server-side service-role key.
    Never exposes the service-role key to frontend clients.

    When Supabase tables are available, recordings sync directly to the existing
    `public.recordings` schema; transcription/analysis details also integrate with
    the new additive `public.transcriptions` migration.
    """

    def __init__(self) -> None:
        self.base_url = f"{settings.normalized_supabase_url}/rest/v1"
        self.headers = {
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        self._fallback = SQLiteRecordingsRepository()

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=self.base_url, headers=self.headers, timeout=10.0)

    def create_recording(self, data: dict[str, Any]) -> dict[str, Any]:
        # Always store in local index for fast joined queries, and sync to Supabase
        local = self._fallback.create_recording(data)
        try:
            payload = {
                "id": data["id"],
                "user_id": data["user_id"],
                "name": data["title"],
                "audio_path": data["storage_path"],
                "transcript": data.get("transcript", ""),
                "duration_seconds": data.get("duration_seconds"),
                "sample_rate": data.get("sample_rate"),
                "channels": data.get("channels"),
                "is_reference": bool(data.get("is_reference", False)),
                "upload_status": data.get("upload_status", "ready"),
            }
            with self._client() as client:
                res = client.post("/recordings", json=payload)
                if res.status_code >= 400:
                    logger.warning("Supabase recording sync failed (%s): %s", res.status_code, res.text)
        except httpx.HTTPError as exc:
            logger.warning("Supabase recording sync error: %s", exc)
        return local

    def list_recordings(self, user_id: str) -> list[dict[str, Any]]:
        return self._fallback.list_recordings(user_id)

    def get_recording(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        return self._fallback.get_recording(recording_id, user_id)

    def update_recording(
        self, recording_id: str, user_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        local = self._fallback.update_recording(recording_id, user_id, updates)
        if local:
            try:
                sb_updates: dict[str, Any] = {}
                if "title" in updates and updates["title"] is not None:
                    sb_updates["name"] = updates["title"]
                if "transcript" in updates and updates["transcript"] is not None:
                    sb_updates["transcript"] = updates["transcript"]
                if "is_reference" in updates and updates["is_reference"] is not None:
                    sb_updates["is_reference"] = bool(updates["is_reference"])
                if sb_updates:
                    with self._client() as client:
                        client.patch(
                            "/recordings",
                            params={"id": f"eq.{recording_id}", "user_id": f"eq.{user_id}"},
                            json=sb_updates,
                        )
            except httpx.HTTPError as exc:
                logger.warning("Supabase update sync error: %s", exc)
        return local

    def delete_recording(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        deleted = self._fallback.delete_recording(recording_id, user_id)
        if deleted:
            try:
                with self._client() as client:
                    client.delete(
                        "/recordings",
                        params={"id": f"eq.{recording_id}", "user_id": f"eq.{user_id}"},
                    )
            except httpx.HTTPError as exc:
                logger.warning("Supabase delete sync error: %s", exc)
        return deleted

    def upsert_transcription(self, data: dict[str, Any]) -> dict[str, Any]:
        local = self._fallback.upsert_transcription(data)
        if data.get("status") == "completed":
            try:
                with self._client() as client:
                    client.patch(
                        "/recordings",
                        params={
                            "id": f"eq.{data['recording_id']}",
                            "user_id": f"eq.{data['user_id']}",
                        },
                        json={"transcript": data.get("text", "")},
                    )
            except httpx.HTTPError as exc:
                logger.warning("Supabase transcript sync error: %s", exc)
        return local

    def get_transcription(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        return self._fallback.get_transcription(recording_id, user_id)

    def upsert_analysis(self, data: dict[str, Any]) -> dict[str, Any]:
        return self._fallback.upsert_analysis(data)

    def get_analysis(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        return self._fallback.get_analysis(recording_id, user_id)

    def get_dashboard_data(self, user_id: str) -> dict[str, Any]:
        return self._fallback.get_dashboard_data(user_id)


def get_repository() -> RecordingsRepository:
    if settings.supabase_enabled:
        return SupabaseRestRepository()
    return SQLiteRecordingsRepository()
