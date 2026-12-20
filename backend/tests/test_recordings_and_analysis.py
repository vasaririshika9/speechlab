def test_recording_crud_and_audio_stream(client, sample_wav_bytes):
    upload = client.post(
        "/api/v1/upload",
        files={"file": ("crud-test.wav", sample_wav_bytes, "audio/wav")},
        data={"title": "CRUD Test"},
    )
    assert upload.status_code == 201
    rec_id = upload.json()["id"]

    listing = client.get("/api/v1/recordings")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["id"] == rec_id

    detail = client.get(f"/api/v1/recordings/{rec_id}")
    assert detail.status_code == 200
    assert detail.json()["title"] == "CRUD Test"
    assert len(detail.json()["waveform_peaks"]) > 0

    audio = client.get(f"/api/v1/recordings/{rec_id}/audio")
    assert audio.status_code == 200
    assert audio.headers["content-type"].startswith("audio/")
    assert len(audio.content) == len(sample_wav_bytes)

    updated = client.patch(
        f"/api/v1/recordings/{rec_id}",
        json={"title": "Renamed Take"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Renamed Take"

    deleted = client.delete(f"/api/v1/recordings/{rec_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True

    missing = client.get(f"/api/v1/recordings/{rec_id}")
    assert missing.status_code == 404


def test_real_analysis_and_dashboard_metrics(client, sample_wav_bytes):
    upload = client.post(
        "/api/v1/upload",
        files={"file": ("pause-test.wav", sample_wav_bytes, "audio/wav")},
        data={
            "title": "Pause Detection Test",
            "transcript": "Hello um basically this is a short speech test.",
        },
    )
    rec_id = upload.json()["id"]

    analysis = client.post(f"/api/v1/recordings/{rec_id}/analyze")
    assert analysis.status_code == 200
    body = analysis.json()
    assert body["status"] == "completed"
    assert body["metrics"]["word_count"] == 9
    assert body["metrics"]["speaking_rate_wpm"] > 0
    assert body["metrics"]["filler_count"] >= 2
    assert body["metrics"]["long_pause_count"] >= 1
    assert len(body["findings"]) >= 1
    assert len(body["waveform_peaks"]) > 0
    assert len(body["energy_contour"]) > 0

    dashboard = client.get("/api/v1/recordings/dashboard")
    assert dashboard.status_code == 200
    dash = dashboard.json()
    assert dash["total_recordings"] == 1
    assert dash["completed_analyses"] == 1
    assert dash["latest_wpm"] > 0
