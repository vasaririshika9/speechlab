from pathlib import Path

from app.api.v1 import deps
from app.main import app


class FakeWhisperService:
    is_available = True

    def transcribe_file(self, audio_path: Path, **kwargs):
        return {
            "status": "completed",
            "language": "en",
            "language_probability": 0.99,
            "model_name": "base",
            "duration_seconds": 2.5,
            "text": "Welcome to SpeechLab testing.",
            "word_count": 4,
            "segments": [
                {
                    "id": 0,
                    "start": 0.0,
                    "end": 2.5,
                    "text": "Welcome to SpeechLab testing.",
                    "words": [
                        {"word": "Welcome", "start": 0.0, "end": 0.5, "probability": 0.99},
                        {"word": "to", "start": 0.5, "end": 0.7, "probability": 0.99},
                        {"word": "SpeechLab", "start": 0.7, "end": 1.6, "probability": 0.98},
                        {"word": "testing.", "start": 1.6, "end": 2.5, "probability": 0.97},
                    ],
                }
            ],
            "error_message": None,
        }

    def search_segments(self, segments, query):
        needle = query.lower()
        return [
            {
                "segment_id": s["id"],
                "text": s["text"],
                "start": s["start"],
                "end": s["end"],
                "time_range": f"0:00–0:02",
            }
            for s in segments
            if needle in s["text"].lower()
        ]


def test_transcription_pipeline_and_phrase_search(client, sample_wav_bytes):
    app.dependency_overrides[deps.get_transcription_service] = lambda: FakeWhisperService()
    try:
        upload = client.post(
            "/api/v1/upload",
            files={"file": ("transcribe-me.wav", sample_wav_bytes, "audio/wav")},
        )
        rec_id = upload.json()["id"]

        res = client.post(f"/api/v1/transcriptions/{rec_id}?sync=true")
        assert res.status_code == 202
        body = res.json()
        assert body["status"] == "completed"
        assert body["language"] == "en"
        assert body["text"] == "Welcome to SpeechLab testing."
        assert len(body["segments"]) == 1

        search = client.get(
            f"/api/v1/recordings/{rec_id}/transcription/search",
            params={"q": "SpeechLab"},
        )
        assert search.status_code == 200
        assert search.json()["total_matches"] == 1
        assert search.json()["matches"][0]["start"] == 0.0
    finally:
        app.dependency_overrides.pop(deps.get_transcription_service, None)
