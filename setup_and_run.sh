#!/usr/bin/env bash
set -euo pipefail

echo "==> 1. Starting MongoDB 7.0 Replica Set (rs0) via Docker..."
docker compose up -d

echo "==> Waiting for MongoDB container to become healthy..."
for i in $(seq 1 20); do
  STATUS=$(docker inspect -f '{{.State.Health.Status}}' abbottabad_ads_mongo 2>/dev/null || echo "starting")
  if [ "$STATUS" = "healthy" ]; then
    echo "    MongoDB (rs0) is healthy."
    break
  fi
  sleep 2
done

echo "==> 2. Installing Python backend dependencies..."
cd backend
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install -q -r requirements.txt

echo "==> 3. Seeding Abbottabad geospatial & 30-day Time-Series database..."
.venv/bin/python scripts/seed_history.py

echo "==> 4. Starting FastAPI backend on http://127.0.0.1:8000 ..."
.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!
trap 'kill $BACKEND_PID 2>/dev/null || true' EXIT

echo "==> 5. Installing & starting Frontend on http://localhost:5173 ..."
cd ../frontend
if [ ! -d "node_modules" ]; then
  npm install
fi
npm run dev
