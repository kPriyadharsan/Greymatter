# Start PSYCHOBOS backend and frontend in separate terminal windows (Windows PowerShell)
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot

Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$repoRoot'; uv run psychobos serve --host 127.0.0.1 --port 8000 --reload"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$repoRoot'; npm run dev:web"

Write-Host "Started FastAPI on http://127.0.0.1:8000 and Vite on http://localhost:5173"
