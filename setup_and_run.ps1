$ErrorActionPreference = "Stop"

Write-Host "==> 1. Starting MongoDB 7.0 Replica Set (rs0) via Docker..."
docker compose up -d

Write-Host "==> Waiting for MongoDB container to become healthy..."
for ($i = 0; $i -lt 25; $i++) {
    $status = docker inspect -f "{{.State.Health.Status}}" abbottabad_ads_mongo 2>$null
    if ($status -eq "healthy") {
        Write-Host "    MongoDB (rs0) is healthy."
        break
    }
    Start-Sleep -Seconds 2
}

Write-Host "==> 2. Installing Python backend dependencies..."
Push-Location backend
if (-not (Test-Path ".venv")) {
    python -m venv .venv
}
.\.venv\Scripts\pip install -q -r requirements.txt

Write-Host "==> 3. Seeding Abbottabad geospatial & 30-day Time-Series database..."
.\.venv\Scripts\python scripts\seed_history.py

Write-Host "==> 4. Starting FastAPI backend on http://127.0.0.1:8000 ..."
$backendProc = Start-Process -FilePath ".\.venv\Scripts\uvicorn.exe" -ArgumentList "main:app --host 127.0.0.1 --port 8000" -PassThru
Pop-Location

Write-Host "==> 5. Installing & starting Frontend on http://localhost:5173 ..."
Push-Location frontend
if (-not (Test-Path "node_modules")) {
    npm install
}
try {
    npm run dev
} finally {
    if ($backendProc -and -not $backendProc.HasExited) {
        Stop-Process -Id $backendProc.Id -Force
    }
    Pop-Location
}
