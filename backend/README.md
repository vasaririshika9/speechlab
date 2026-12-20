# SpeechLab Backend API

Modular **FastAPI** backend for audio upload, real acoustic analysis, speech-to-text transcription (`faster-whisper`), temporal grounding, and recording management.

## Architecture

```text
app/
├── main.py                       # FastAPI app, CORS, lifespan, error handlers
├── core/
│   ├── config.py                 # Pydantic settings from environment / .env
│   ├── security.py               # Supabase JWT verification & dev fallback
│   ├── logging.py                # Structured stdout logging
│   └── exception_handlers.py     # Consistent JSON error responses
├── database/
│   └── client.py                 # SQLite schema & connection helper
├── repositories/
│   ├── base.py                   # Abstract repository interface
│   ├── sqlite_repo.py            # Local SQLite persistence
│   └── supabase_repo.py          # Supabase PostgREST sync repository
├── schemas/                      # Pydantic request/response contracts
├── services/
│   ├── storage_service.py        # Safe user-scoped local audio storage
│   ├── audio_service.py          # Validation, metadata, waveform, energy, F0
│   ├── transcription_service.py  # faster-whisper integration & segment search
│   └── analysis_service.py       # WPM, fillers, pauses, grounded findings
├── utils/
│   └── audio_utils.py            # Filename sanitization, magic-byte checks
└── api/
    └── v1/
        ├── router.py             # /api/v1 router
        └── endpoints/            # health, auth, upload, recordings, transcription, analysis
```

## Local Setup (PowerShell)

```powershell
Set-Location .\project\backend
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python -m pip install -r requirements.txt
python -m app.main
```

API: `http://127.0.0.1:8000`  
Swagger Docs: `http://127.0.0.1:8000/docs`

## Run Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -c pytest.ini tests -v
```

## Key Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Health check |
| `GET` | `/api/v1/health` | Versioned health check |
| `GET` | `/api/v1/auth/me` | Auth & persistence backend status |
| `POST` | `/api/v1/upload` | Validate & upload audio (`WAV`, `MP3`, `M4A`, `FLAC`, `OGG`, `WEBM`) |
| `GET` | `/api/v1/recordings` | List user recordings |
| `GET` | `/api/v1/recordings/dashboard` | Real aggregated dashboard metrics |
| `GET` | `/api/v1/recordings/{id}` | Recording metadata & waveform peaks |
| `PATCH` | `/api/v1/recordings/{id}` | Update title/transcript/reference flag |
| `GET` | `/api/v1/recordings/{id}/audio` | Stream original audio (supports HTTP range seeking) |
| `DELETE` | `/api/v1/recordings/{id}` | Delete recording & stored file |
| `POST` | `/api/v1/transcriptions/{id}` | Queue `faster-whisper` transcription (`?sync=true` optional) |
| `GET` | `/api/v1/recordings/{id}/transcription` | Get transcript & timestamped segments |
| `GET` | `/api/v1/recordings/{id}/transcription/search?q=` | Locate phrases with timestamps |
| `POST` | `/api/v1/recordings/{id}/analyze` | Run acoustic & transcript analysis |
| `GET` | `/api/v1/recordings/{id}/analysis` | Retrieve analysis, contours & grounded findings |

## Deployment (Render)

See [render.yaml](render.yaml). Set `REQUIRE_AUTH=true`, `CORS_ORIGINS`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_JWT_SECRET` in Render's environment settings.
