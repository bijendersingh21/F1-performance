# F1 Performance Intelligence (`f1pi`)

Production-ready Formula 1 analytical platform (2022–2026) combining a reproducible SQLite/OpenF1 data engine, FastAPI backend, and TypeScript + React + Tailwind v4 frontend.

## Core Rules Enforced
- **Descriptive only:** No race prediction, no rookie rankings, no overall single driver rating.
- **Scope & Eras:** Covers **2022–2026**; `2022–2025` (`ground_effect_2022_2025`) and `2026` (`regs_2026`, marked in progress) are never compared across eras (enforced in both engine & API HTTP 400).
- **Teammate Comparison:** Single season only, no pooling, detailed metrics gated on **`>= 15` shared Grand Prix starts** (`"Not enough data to compare"` below 15).
- **Sprint Exclusion:** Sprint sessions are excluded from analytical points/results (stored separately only for official standings verification).
- **Mechanical DNFs:** Excluded from driver finishing comparisons and kept separate from Car Pace via a dedicated reliability rate.
- **Weather Separation:** Dry sessions feed main car pace (`1.0`), mixed sessions get lower weight (`0.5`), and wet sessions are reported separately.
- **No Teamwork Event Log:** Dropped for v1.

## Running the Production Web App
```powershell
# Start the production FastAPI server (serves compiled frontend/dist + /api/* + /api/docs)
$env:PYTHONPATH = "src"
python -m f1pi.cli serve --host 127.0.0.1 --port 8000
```
Then open `http://127.0.0.1:8000` (API Swagger docs at `http://127.0.0.1:8000/api/docs`).

## Rebuilding Frontend Bundle
```powershell
cd frontend
npm install
npm run build
```

## Data Pipeline & Verification Commands
```powershell
# Rebuild SQLite DB from cached raw Jolpica JSON
python -m f1pi.cli rebuild

# Sync cached OpenF1 sessions (weather, pit_stops, lap_times, overtakes)
python -m f1pi.cli openf1-sync --tau 1.404

# Reconcile GP + Sprint points against official standings
python -m f1pi.cli verify 2024

# Run full backend + analytical test suite
python -m pytest -v
```

## Free Deployment (Docker)

### Option A: Render / Koyeb (Free Tier via GitHub)
1. Push this repository to GitHub (`.gitignore` already excludes `node_modules/`, `data/raw/jolpica/`, and large `intervals.json` files).
2. On **Render**, choose **New → Blueprint** (uses `render.yaml`) or **New → Web Service** (Docker runtime).
3. Health check `/api/health` and dynamic `$PORT` binding work out of the box.

### Option B: Hugging Face Spaces (Free Docker SDK)
1. Create a new **Docker** Space on Hugging Face (`sdk: docker`).
2. Copy the YAML frontmatter from `deploy/huggingface_README.md` to the top of `README.md` (sets `app_port: 7860`).
3. Push the repo to your Space remote (`git push https://huggingface.co/spaces/<user>/<space> main`).

