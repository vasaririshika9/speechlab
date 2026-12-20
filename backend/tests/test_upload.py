def test_upload_valid_wav(client, sample_wav_bytes):
    res = client.post(
        "/api/v1/upload",
        files={"file": ("demo-talk.wav", sample_wav_bytes, "audio/wav")},
        data={"title": "Demo Talk", "transcript": "Hello world this is a test."},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["title"] == "Demo Talk"
    assert body["sample_rate"] == 16000
    assert body["channels"] == 1
    assert body["duration_seconds"] > 2.0
    assert body["audio_url"].endswith(f"/api/v1/recordings/{body['id']}/audio")


def test_upload_rejects_unsupported_extension(client):
    res = client.post(
        "/api/v1/upload",
        files={"file": ("notes.txt", b"not audio content at all", "text/plain")},
    )
    assert res.status_code == 400
    assert "Unsupported audio format" in res.json()["error"]["message"]


def test_upload_rejects_fake_wav_magic_bytes(client):
    res = client.post(
        "/api/v1/upload",
        files={"file": ("fake.wav", b"this is definitely not a wav file", "audio/wav")},
    )
    assert res.status_code == 400
    assert "does not match a valid .wav" in res.json()["error"]["message"]
