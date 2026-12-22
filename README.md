# AbbottabadAds — MongoDB 7.0 Spatial-Temporal Urban Database Workbench

**Course:** Advanced Database Systems  
**Author:** Moaz Muhammad (`FA23-BCS-044`) — COMSATS University Islamabad, Abbottabad Campus  
**Stack:** MongoDB 7.0 (Replica Set `rs0`), FastAPI (Python / PyMongo Async), React + TypeScript + Vite + Leaflet (OpenStreetMap)

---

## Prerequisites
- **Docker Desktop** (or Docker Engine + Compose) — runs MongoDB 7.0 (`rs0`)
- **Python 3.11+**
- **Node.js 18+** (with `npm`)

---

## Quick Start (Clone & Run)

### Option A — Automated Script

**Linux / macOS:**
```bash
git clone https://github.com/moazm01/AbbottabadAds.git
cd AbbottabadAds
chmod +x setup_and_run.sh
./setup_and_run.sh
```

**Windows (PowerShell):**
```powershell
git clone https://github.com/moazm01/AbbottabadAds.git
cd AbbottabadAds
.\setup_and_run.ps1
```

### Option B — Manual 4-Step Setup (Any OS)

**1. Start MongoDB 7.0 Replica Set (`rs0`):**
```bash
docker compose up -d
```
Wait ~5–10 seconds until `abbottabad_ads_mongo` is healthy (`docker ps`).

**2. Set up Python backend & seed the database:**
```bash
cd backend
python3 -m venv .venv
# Linux/macOS:
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/seed_history.py
.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000

# Windows (PowerShell):
# .venv\Scripts\pip install -r requirements.txt
# .venv\Scripts\python scripts\seed_history.py
# .venv\Scripts\uvicorn main:app --host 127.0.0.1 --port 8000
```

**3. Start the Frontend (new terminal):**
```bash
cd frontend
npm install
npm run dev
```

**4. Open the App:**
- **Frontend Workbench:** http://localhost:5173/
- **Backend API Docs (Swagger):** http://127.0.0.1:8000/docs

---

## Inspecting MongoDB Directly (`mongosh` & Compass)

- **Open `mongosh` inside Docker:**
  ```bash
  docker exec -it abbottabad_ads_mongo mongosh abbottabad_ads
  ```
  Useful commands inside `mongosh`:
  ```javascript
  show collections
  rs.status().set
  db.getCollectionInfos({name: "issue_reports"})[0].options.validator
  db.issue_reports.getIndexes()
  db.environment_readings.countDocuments()
  db.corridor_health_snapshots.find({}, {_id: 0})
  ```
- **MongoDB Compass URI:**
  ```text
  mongodb://localhost:27017/?replicaSet=rs0&directConnection=true
  ```

---

## Running Queries & Automated Tests from Terminal

```bash
# Run all 15 MongoDB aggregation pipelines with live explain("executionStats")
cd backend && .venv/bin/python scripts/demo_queries_showcase.py --only all

# Run full pytest suite (all 15 queries, index speedup, $jsonSchema rejection, ACID commit + rollback)
cd backend && .venv/bin/pytest tests/test_api.py -v
```

---

## Key Database Features
- **8-Collection Hybrid Schema:** 2 native Time-Series collections (`environment_readings`, `traffic_observations`) + 6 strict `$jsonSchema`-validated collections (`urban_assets`, `monitoring_stations`, `issue_reports`, `users`, `data_sources`, `corridor_health_snapshots`).
- **Indexing:** `2dsphere` geospatial indexes (including sparse 75m road buffer polygons), Time-Series ESR compound indexes, Partial compound index on open issues (`partialFilterExpression: {status: "open"}`), and unique constraints.
- **Multi-Document ACID Transactions:** Atomic resolution across `issue_reports` and `urban_assets` inside `session.start_transaction()` with simulated mid-transaction rollback testing.
- **Real-Time Change Streams:** Watches `issue_reports` on replica set `rs0` and streams live updates over WebSockets.
- **15 Aggregation Pipelines:** Geospatial proximity `$lookup` + Haversine, cross-collection Time-Series `$dateTrunc`, `$setWindowFields` (`$avg`/`$stdDevPop`/`$denseRank`/`$sum`/`$shift`), `$densify` + linear `$fill`, 3-hop `$graphLookup`, `$geoWithin` polygons, `$facet`, `$unionWith`, `$filter`/`$reduce`, live `explain("executionStats")`, and MongoDB 7.0 `$percentile` + `$median` + `$merge`.
