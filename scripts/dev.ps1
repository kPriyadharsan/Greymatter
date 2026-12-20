# Start Grey Matter backend and frontend in separate terminal windows (Windows PowerShell)
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot

# Windows async Psycopg 3 requires SelectorEventLoop (Linux/Vercel unaffected).
$backendCmd = "Set-Location '$repoRoot'; uv run --project backend python -c ""import asyncio, uvicorn; async def main(): s = uvicorn.Server(uvicorn.Config('greymatter.main:app', host='127.0.0.1', port=8000, reload=False)); await s.serve()
with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as r: r.run(main())"""

Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$repoRoot'; npm run dev:web"

Write-Host "Started FastAPI on http://127.0.0.1:8000 and Vite on http://localhost:5173"
