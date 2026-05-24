# dev.ps1 — start backend + frontend dev servers
# Backend:  http://localhost:8765  (FastAPI)
# Frontend: http://localhost:5173  (Vite, proxies /api → :8765)

$Root = $PSScriptRoot

# Start backend in a new window
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "cd '$Root'; Write-Host 'Backend starting...' -ForegroundColor Cyan; uv run python -m app.main"
) -WindowStyle Normal

Start-Sleep -Seconds 2

# Start frontend in a new window
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "cd '$Root\frontend'; Write-Host 'Frontend starting...' -ForegroundColor Green; npm run dev"
) -WindowStyle Normal

Start-Sleep -Seconds 3

# Open browser on the Vite dev server (hot-reload, proxies API)
Start-Process "http://localhost:5173"

Write-Host ""
Write-Host "Dev servers started:" -ForegroundColor White
Write-Host "  Backend  ->  http://localhost:8765" -ForegroundColor Cyan
Write-Host "  Frontend ->  http://localhost:5173  (use this one)" -ForegroundColor Green
Write-Host ""
Write-Host "Close the two PowerShell windows to stop servers." -ForegroundColor DarkGray
