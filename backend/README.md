# SpeechLab Backend

The backend is a Python 3.11 FastAPI service, kept separate from the Vite frontend.
It currently provides a health check and API infrastructure only; audio analysis is
not implemented.

## Requirements

- Python 3.11
- PowerShell (for the commands below)

## Run in VS Code PowerShell

Open the SpeechLab workspace in VS Code and select a Python 3.11 interpreter with
**Python: Select Interpreter**. In the integrated PowerShell terminal, run:

```powershell
Set-Location .\project\backend
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python -m pip install -r requirements.txt
python -m app.main
```

Confirm `python --version` reports Python 3.11 before creating the virtual
environment. If PowerShell blocks activation, allow it for the current terminal
only with `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process`, then
activate the environment again.

The API listens at <http://127.0.0.1:8000>. Interactive Swagger documentation is
available at <http://127.0.0.1:8000/docs>, and ReDoc is at
<http://127.0.0.1:8000/redoc>.

## Check the health endpoint

In another PowerShell terminal, run:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

The response is:

```json
{
  "status": "ok",
  "service": "SpeechLab API"
}
```

Configuration is read from this directory's `.env` file and can also be supplied
through environment variables. `CORS_ORIGINS` is a JSON array; its default allows
the Vite development origins `http://localhost:5173` and
`http://127.0.0.1:5173`.
