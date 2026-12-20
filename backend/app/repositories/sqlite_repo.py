import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.database.client import get_sqlite_conn, init_sqlite_db
from app.repositories.base import RecordingsRepository


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_json(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


class SQLiteRecordingsRepository(RecordingsRepository):
    """Local SQLite persistence for recordings, transcriptions, and analyses."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = init_sqlite_db(db_path)

    def _recording_row_to_dict(self, row: Any) -> dict[str, Any]:
        d = dict(row)
        d["is_reference"] = bool(d.get("is_reference", 0))
        d["waveform_peaks"] = _parse_json(d.pop("waveform_peaks_json", "[]"), [])
        return d

    def _transcription_row_to_dict(self, row: Any) -> dict[str, Any]:
        d = dict(row)
        d["segments"] = _parse_json(d.pop("segments_json", "[]"), [])
        return d

    def _analysis_row_to_dict(self, row: Any) -> dict[str, Any]:
        d = dict(row)
        d["metadata"] = _parse_json(d.pop("metadata_json", "{}"), {})
        d["metrics"] = _parse_json(d.pop("metrics_json", "{}"), {})
        d["pauses"] = _parse_json(d.pop("pauses_json", "[]"), [])
        d["findings"] = _parse_json(d.pop("findings_json", "[]"), [])
        d["waveform_peaks"] = _parse_json(d.pop("waveform_peaks_json", "[]"), [])
        d["energy_contour"] = _parse_json(d.pop("energy_contour_json", "[]"), [])
        d["rate_contour"] = _parse_json(d.pop("rate_contour_json", "[]"), [])
        d["pitch_contour"] = _parse_json(d.pop("pitch_contour_json", "[]"), [])
        return d

    def create_recording(self, data: dict[str, Any]) -> dict[str, Any]:
        now = _utc_now_iso()
        record = {
            "id": data["id"],
            "user_id": data["user_id"],
            "title": data["title"],
            "filename": data["filename"],
            "content_type": data["content_type"],
            "file_size_bytes": int(data["file_size_bytes"]),
            "storage_path": data["storage_path"],
            "duration_seconds": data.get("duration_seconds"),
            "sample_rate": data.get("sample_rate"),
            "channels": data.get("channels"),
            "upload_status": data.get("upload_status", "ready"),
            "transcript": data.get("transcript", ""),
            "is_reference": 1 if data.get("is_reference") else 0,
            "waveform_peaks_json": json.dumps(data.get("waveform_peaks", [])),
            "created_at": data.get("created_at", now),
            "updated_at": data.get("updated_at", now),
        }
        with get_sqlite_conn(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO recordings (
                    id, user_id, title, filename, content_type, file_size_bytes,
                    storage_path, duration_seconds, sample_rate, channels,
                    upload_status, transcript, is_reference, waveform_peaks_json,
                    created_at, updated_at
                ) VALUES (
                    :id, :user_id, :title, :filename, :content_type, :file_size_bytes,
                    :storage_path, :duration_seconds, :sample_rate, :channels,
                    :upload_status, :transcript, :is_reference, :waveform_peaks_json,
                    :created_at, :updated_at
                )
                """,
                record,
            )
            row = conn.execute(
                "SELECT * FROM recordings WHERE id = ?", (record["id"],)
            ).fetchone()
        return self._recording_row_to_dict(row)

    def list_recordings(self, user_id: str) -> list[dict[str, Any]]:
        with get_sqlite_conn(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT
                    r.*,
                    t.status AS transcription_status,
                    t.language AS language,
                    t.word_count AS word_count,
                    a.status AS analysis_status,
                    a.metrics_json AS analysis_metrics_json
                FROM recordings r
                LEFT JOIN transcriptions t ON t.recording_id = r.id
                LEFT JOIN analyses a ON a.recording_id = r.id
                WHERE r.user_id = ?
                ORDER BY r.created_at DESC
                """,
                (user_id,),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            item = self._recording_row_to_dict(row)
            metrics = _parse_json(item.pop("analysis_metrics_json", "{}"), {})
            item["transcription_status"] = item.get("transcription_status") or "pending"
            item["analysis_status"] = item.get("analysis_status") or "pending"
            item["speaking_rate_wpm"] = metrics.get("speaking_rate_wpm")
            results.append(item)
        return results

    def get_recording(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        with get_sqlite_conn(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT
                    r.*,
                    t.status AS transcription_status,
                    t.language AS language,
                    t.word_count AS word_count,
                    a.status AS analysis_status,
                    a.metrics_json AS analysis_metrics_json
                FROM recordings r
                LEFT JOIN transcriptions t ON t.recording_id = r.id
                LEFT JOIN analyses a ON a.recording_id = r.id
                WHERE r.id = ? AND r.user_id = ?
                """,
                (recording_id, user_id),
            ).fetchone()
        if not row:
            return None
        item = self._recording_row_to_dict(row)
        metrics = _parse_json(item.pop("analysis_metrics_json", "{}"), {})
        item["transcription_status"] = item.get("transcription_status") or "pending"
        item["analysis_status"] = item.get("analysis_status") or "pending"
        item["speaking_rate_wpm"] = metrics.get("speaking_rate_wpm")
        return item

    def update_recording(
        self, recording_id: str, user_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        allowed = {"title", "transcript", "is_reference", "upload_status", "duration_seconds"}
        filtered = {k: v for k, v in updates.items() if k in allowed and v is not None}
        if not filtered:
            return self.get_recording(recording_id, user_id)

        if "is_reference" in filtered:
            filtered["is_reference"] = 1 if filtered["is_reference"] else 0
        filtered["updated_at"] = _utc_now_iso()

        set_clause = ", ".join(f"{k} = :{k}" for k in filtered)
        filtered["recording_id"] = recording_id
        filtered["user_id"] = user_id

        with get_sqlite_conn(self.db_path) as conn:
            cur = conn.execute(
                f"UPDATE recordings SET {set_clause} WHERE id = :recording_id AND user_id = :user_id",
                filtered,
            )
            if cur.rowcount == 0:
                return None
        return self.get_recording(recording_id, user_id)

    def delete_recording(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        existing = self.get_recording(recording_id, user_id)
        if not existing:
            return None
        with get_sqlite_conn(self.db_path) as conn:
            conn.execute(
                "DELETE FROM recordings WHERE id = ? AND user_id = ?",
                (recording_id, user_id),
            )
        return existing

    def upsert_transcription(self, data: dict[str, Any]) -> dict[str, Any]:
        now = _utc_now_iso()
        record = {
            "recording_id": data["recording_id"],
            "user_id": data["user_id"],
            "status": data.get("status", "pending"),
            "language": data.get("language"),
            "language_probability": data.get("language_probability"),
            "model_name": data.get("model_name"),
            "duration_seconds": data.get("duration_seconds"),
            "text": data.get("text", ""),
            "word_count": int(data.get("word_count", 0)),
            "segments_json": json.dumps(data.get("segments", [])),
            "error_message": data.get("error_message"),
            "created_at": data.get("created_at", now),
            "updated_at": now,
        }
        with get_sqlite_conn(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO transcriptions (
                    recording_id, user_id, status, language, language_probability,
                    model_name, duration_seconds, text, word_count, segments_json,
                    error_message, created_at, updated_at
                ) VALUES (
                    :recording_id, :user_id, :status, :language, :language_probability,
                    :model_name, :duration_seconds, :text, :word_count, :segments_json,
                    :error_message, :created_at, :updated_at
                )
                ON CONFLICT(recording_id) DO UPDATE SET
                    status = excluded.status,
                    language = excluded.language,
                    language_probability = excluded.language_probability,
                    model_name = excluded.model_name,
                    duration_seconds = excluded.duration_seconds,
                    text = excluded.text,
                    word_count = excluded.word_count,
                    segments_json = excluded.segments_json,
                    error_message = excluded.error_message,
                    updated_at = excluded.updated_at
                """,
                record,
            )
            if record["status"] == "completed" and record["text"]:
                conn.execute(
                    "UPDATE recordings SET transcript = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                    (record["text"], now, record["recording_id"], record["user_id"]),
                )
            row = conn.execute(
                "SELECT * FROM transcriptions WHERE recording_id = ? AND user_id = ?",
                (record["recording_id"], record["user_id"]),
            ).fetchone()
        return self._transcription_row_to_dict(row)

    def get_transcription(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        with get_sqlite_conn(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM transcriptions WHERE recording_id = ? AND user_id = ?",
                (recording_id, user_id),
            ).fetchone()
        return self._transcription_row_to_dict(row) if row else None

    def upsert_analysis(self, data: dict[str, Any]) -> dict[str, Any]:
        now = _utc_now_iso()
        record = {
            "id": data["id"],
            "recording_id": data["recording_id"],
            "user_id": data["user_id"],
            "status": data.get("status", "pending"),
            "pipeline_version": data.get("pipeline_version", "speechlab-1.0"),
            "metadata_json": json.dumps(data.get("metadata", {})),
            "metrics_json": json.dumps(data.get("metrics", {})),
            "pauses_json": json.dumps(data.get("pauses", [])),
            "findings_json": json.dumps(data.get("findings", [])),
            "waveform_peaks_json": json.dumps(data.get("waveform_peaks", [])),
            "energy_contour_json": json.dumps(data.get("energy_contour", [])),
            "rate_contour_json": json.dumps(data.get("rate_contour", [])),
            "pitch_contour_json": json.dumps(data.get("pitch_contour", [])),
            "error_message": data.get("error_message"),
            "created_at": data.get("created_at", now),
            "completed_at": data.get("completed_at"),
        }
        with get_sqlite_conn(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO analyses (
                    id, recording_id, user_id, status, pipeline_version,
                    metadata_json, metrics_json, pauses_json, findings_json,
                    waveform_peaks_json, energy_contour_json, rate_contour_json,
                    pitch_contour_json, error_message, created_at, completed_at
                ) VALUES (
                    :id, :recording_id, :user_id, :status, :pipeline_version,
                    :metadata_json, :metrics_json, :pauses_json, :findings_json,
                    :waveform_peaks_json, :energy_contour_json, :rate_contour_json,
                    :pitch_contour_json, :error_message, :created_at, :completed_at
                )
                ON CONFLICT(recording_id) DO UPDATE SET
                    status = excluded.status,
                    pipeline_version = excluded.pipeline_version,
                    metadata_json = excluded.metadata_json,
                    metrics_json = excluded.metrics_json,
                    pauses_json = excluded.pauses_json,
                    findings_json = excluded.findings_json,
                    waveform_peaks_json = excluded.waveform_peaks_json,
                    energy_contour_json = excluded.energy_contour_json,
                    rate_contour_json = excluded.rate_contour_json,
                    pitch_contour_json = excluded.pitch_contour_json,
                    error_message = excluded.error_message,
                    completed_at = excluded.completed_at
                """,
                record,
            )
            row = conn.execute(
                "SELECT * FROM analyses WHERE recording_id = ? AND user_id = ?",
                (record["recording_id"], record["user_id"]),
            ).fetchone()
        return self._analysis_row_to_dict(row)

    def get_analysis(self, recording_id: str, user_id: str) -> dict[str, Any] | None:
        with get_sqlite_conn(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM analyses WHERE recording_id = ? AND user_id = ?",
                (recording_id, user_id),
            ).fetchone()
        return self._analysis_row_to_dict(row) if row else None

    def get_dashboard_data(self, user_id: str) -> dict[str, Any]:
        with get_sqlite_conn(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT
                    r.id, r.title, r.created_at, r.duration_seconds,
                    t.status AS transcription_status,
                    a.status AS analysis_status,
                    a.metrics_json,
                    a.completed_at
                FROM recordings r
                LEFT JOIN transcriptions t ON t.recording_id = r.id
                LEFT JOIN analyses a ON a.recording_id = r.id
                WHERE r.user_id = ?
                ORDER BY r.created_at ASC
                """,
                (user_id,),
            ).fetchall()

        total_recordings = len(rows)
        completed_transcriptions = sum(
            1 for r in rows if r["transcription_status"] == "completed"
        )
        completed_analyses = sum(1 for r in rows if r["analysis_status"] == "completed")

        pace_history: list[dict[str, Any]] = []
        pause_frequency_history: list[dict[str, Any]] = []
        pause_duration_history: list[dict[str, Any]] = []

        latest_wpm: float | None = None
        latest_filler_rate: float | None = None
        latest_title: str | None = None

        for r in rows:
            if r["analysis_status"] != "completed":
                continue
            metrics = _parse_json(r["metrics_json"], {})
            label_date = (r["created_at"] or "")[:10]
            wpm = metrics.get("speaking_rate_wpm")
            if wpm is not None:
                pace_history.append(
                    {
                        "recording_id": r["id"],
                        "title": r["title"],
                        "date": label_date,
                        "value": wpm,
                    }
                )
                latest_wpm = wpm
                latest_title = r["title"]
            if metrics.get("filler_rate_per_min") is not None:
                latest_filler_rate = metrics.get("filler_rate_per_min")
            if metrics.get("long_pauses_per_min") is not None:
                pause_frequency_history.append(
                    {
                        "recording_id": r["id"],
                        "title": r["title"],
                        "date": label_date,
                        "value": metrics.get("long_pauses_per_min"),
                    }
                )
            if metrics.get("avg_long_pause_seconds") is not None:
                pause_duration_history.append(
                    {
                        "recording_id": r["id"],
                        "title": r["title"],
                        "date": label_date,
                        "value": metrics.get("avg_long_pause_seconds"),
                    }
                )

        return {
            "total_recordings": total_recordings,
            "completed_transcriptions": completed_transcriptions,
            "completed_analyses": completed_analyses,
            "latest_wpm": latest_wpm,
            "latest_filler_rate": latest_filler_rate,
            "latest_recording_title": latest_title,
            "pace_history": pace_history,
            "pause_frequency_history": pause_frequency_history,
            "pause_duration_history": pause_duration_history,
        }
