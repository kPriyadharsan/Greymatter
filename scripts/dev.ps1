# Start Grey Matter backend and frontend in separate terminal windows (Windows PowerShell)
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot

# `greymatter serve` automatically selects SelectorEventLoop on Windows for async Psycopg 3.
$backendCmd = "Set-Location '$repoRoot'; uv run --project backend greymatter serve --host 127.0.0.1 --port 8000 --reload"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$repoRoot'; npm run dev:web"

Write-Host "Started FastAPI on http://127.0.0.1:8000 and Vite on http://localhost:5173"
