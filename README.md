# 🛰️ GeoGuard

### Multi-Agent Satellite Monitoring and Land-Use Risk Assessment System

Explore satellite imagery, classify land use, detect change between two dates,
screen for floods and generate reports, all behind Google sign-in.

[![Tests](https://github.com/CSE327Project/GeoGuard-Multi-Agent-Satellite-Monitoring-Land-Use-Risk-Assessment-System/actions/workflows/tests.yml/badge.svg)](https://github.com/CSE327Project/GeoGuard-Multi-Agent-Satellite-Monitoring-Land-Use-Risk-Assessment-System/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.11%20|%203.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?logo=pytorch&logoColor=white)
![Tests](https://img.shields.io/badge/tests-315%20passing-brightgreen)
![Coverage](https://img.shields.io/badge/coverage-97%25-brightgreen)

</div>

---

## Overview

GeoGuard is a web platform for analysing satellite imagery. A user signs in with
Google and can browse maps, classify what an image shows (forest, river, crops,
buildings and so on), compare two dates to see what changed, screen an image for
flooding, search Sentinel-2 scenes and produce a written report.

A **coordinator** receives each analysis request and hands it to the right
**AI agent**. The agents and their trained models run inside the backend, so one
server is all you need.

## Features

| Feature | What it does |
|---|---|
| **Map Explorer** | Search any place; satellite, street and terrain layers; download the visible map as an image |
| **Satellite Analysis** | Classifies an image into 10 land-use classes with a ResNet18 model trained on EuroSAT |
| **Change Detection** | *Pixel comparison* for any two pictures, or an *AI model* (Siamese U-Net) for two 13-band Sentinel-2 GeoTIFFs, with a red change overlay |
| **Flood Assessment** | Water screening with the NDWI index (GeoTIFF) or colour rules (pictures); an earlier image marks the newly flooded area |
| **Sentinel-2 scene search** | Finds scenes by area, dates and cloud cover through the Copernicus catalogue |
| **Reports** | Builds a readable summary of location, layer and change results. Rule-based, no LLM or API key needed |
| **Google sign-in** | OpenID Connect (authorization code with PKCE), secure HttpOnly session cookie. Every feature page requires sign-in |
| **Two interfaces** | A React app and a standalone HTML UI, both using the same backend |

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>React app or HTML UI] -->|HTTPS + session cookie| B

    subgraph B[GeoGuard backend - FastAPI :8000]
        A[Google sign-in<br/>and session check]
        R[Search, map download,<br/>pixel change, reports]
        C{{AI Coordinator<br/>POST /api/ai/analyze}}
        A --> R
        A --> C
    end

    C -->|land_use| L[Land-use Agent<br/>ResNet18 / EuroSAT]
    C -->|change_detection| D[Change Detection Agent<br/>Siamese U-Net]
    C -->|satellite_search| S[Satellite Data Agent<br/>Copernicus catalogue]
    C -->|flood_screening| F[Flood Screening Agent<br/>water index]

    B --> G[(SQLite<br/>users)]
    B -.-> X[Google, Nominatim,<br/>map tile servers]
```

The browser only ever talks to the backend. Models and agent code live in
`multi-agent-backend/` and are loaded on first use. See
[`backend/AGENTS.md`](backend/AGENTS.md) for the agent API.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI, Pydantic, httpx, SQLite, PyJWT |
| AI / imaging | PyTorch, torchvision, rasterio, NumPy, Pillow |
| Frontend | React 19, Vite, Leaflet / React-Leaflet |
| Standalone UI | HTML, CSS, JavaScript, Leaflet |
| Testing | pytest, pytest-cov, headless Chrome (end-to-end), GitHub Actions |

## Repository structure

```
GeoGuard/
├── backend/               FastAPI app, tests, environment template
│   ├── app/               routes, services, models, config
│   └── tests/             315 automated tests
├── frontend/              React app (Vite)
├── index.html             Standalone HTML UI (Live Server)
├── multi-agent-backend/   AI agents and trained model files
├── testing/               Test plan, test cases, system tests, report, evidence
├── .github/workflows/     Continuous integration
├── setup.bat              One-time setup (Windows)
├── start-backend.bat      Start the API on port 8000
├── start-frontend.bat     Start the React app on port 5173
└── *.pdf, *.docx, *.png   SRS, presentation and UML diagrams
```

## Getting started

### Requirements
- Python 3.11 or 3.12
- Node.js 20 or newer
- A Google account for sign-in (see [Google sign-in](#google-sign-in))

### Quick start (Windows)
1. Double-click **`setup.bat`** (creates the virtual environment, installs packages, creates `backend\.env`).
2. Edit `backend\.env` (see below).
3. Double-click **`start-backend.bat`** and **`start-frontend.bat`**.
4. Open <http://localhost:5173>, or open `index.html` with VS Code **Live Server**.

### Manual setup

```powershell
# Backend
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt        # includes PyTorch: large first download
copy .env.example .env
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev                            # http://localhost:5173
```

On macOS or Linux, use `source .venv/bin/activate` and `cp .env.example .env`.

Check that it works: <http://localhost:8000/api/health> should answer `ok`, and
<http://localhost:8000/docs> shows the interactive API documentation.

### Google sign-in

Fill in `backend/.env`:

| Variable | Value |
|---|---|
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | From [Google Cloud Console](https://console.cloud.google.com/apis/credentials) → OAuth client ID → *Web application* |
| Authorized redirect URI | `http://localhost:8000/api/auth/google/callback` |
| `SESSION_SECRET` | Long random text: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |

Add your Gmail (and teammates') as **test users** on the OAuth consent screen.
For quick development without Google, set `AUTH_REQUIRED=false`.

> **Security:** secrets stay in `backend/.env` only. That file and `client_secret*.json` are git-ignored. Never commit them or share them in chat.

### Model files

The trained weights are in `multi-agent-backend/models/`
(`geoguard_eurosat_resnet18_best.pth`, `geoguard_siamese_unet_oscd.pth`).
Keep that folder next to `backend/`. `GET /api/ai/status` (signed in) reports
whether each agent is ready.

## API overview

Interactive documentation: <http://localhost:8000/docs>. Errors are always `{"error": "message"}`.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Service check (public) |
| GET | `/api/auth/google/login` | Start Google sign-in |
| GET | `/api/auth/me` | Current user |
| POST | `/api/auth/logout` | Sign out |
| GET | `/api/search` | Place search |
| GET | `/api/imagery` | Download a map image (satellite, street, terrain) |
| POST | `/api/change-detection` | Pixel-difference change detection |
| POST | `/api/reports` | Generate a report |
| POST | `/api/ai/analyze` | AI coordinator: `task` = `land_use`, `change_detection`, `satellite_search`, `flood_screening` |
| GET | `/api/ai/status` | Which agents are ready |

All endpoints except health and sign-in need a signed-in user.

## Testing

GeoGuard is tested at three levels: **unit** (white-box), **integration** (black-box API
requests) and **system** (real browser, both UIs).

```powershell
cd backend
pip install -r requirements-dev.txt
pytest -q --cov=app --cov-report=term-missing
```

| Level | Result |
|---|---|
| Unit and integration (pytest) | **315 passed** |
| System / end-to-end (browser) | **157 of 157 checks passed** |
| Line coverage | **97 %** |

Test plan, 223 documented test cases, system tests, report and screenshots are in
[`testing/`](testing/README.md). Tests run automatically on every push through GitHub Actions.

## Screenshots

| Land-use analysis | Flood assessment |
|---|---|
| ![Analysis](testing/evidence/shot_analysis_html.png) | ![Flood](testing/evidence/shot_flood_html.png) |
| **AI change detection** | **Sentinel-2 scene search** |
| ![Change detection](testing/evidence/shot_ai_change_html.png) | ![Scenes](testing/evidence/shot_scene_html.png) |

## Troubleshooting

| Problem | Fix |
|---|---|
| "Cannot reach the GeoGuard server" | The backend is not running on port 8000 |
| Google sign-in fails | Check the three `.env` values and the redirect URI, then restart the backend |
| An AI agent shows "unavailable" | `pip install -r requirements.txt` in the backend environment; keep `multi-agent-backend/` beside `backend/` |
| PowerShell blocks `Activate.ps1` | `Set-ExecutionPolicy -Scope Process Bypass` |
| HTML UI shows raw code in Live Server | Use the `index.html` from this folder |
| Port already in use | Close the old terminal, or set `VITE_API_URL` in `frontend/.env` |

## Limitations

- Land-use classification uses a model trained on EuroSAT (Sentinel-2, Europe); results on other imagery are indicative only.
- The AI change-detection model needs two co-registered 13-band Sentinel-2 GeoTIFFs (published test scores: F1 0.40, IoU 0.25).
- Flood Assessment is **water screening, not a flood forecast**. Clouds, shadows and muddy water can mislead it, especially for ordinary pictures.
- Nothing here is intended for emergency decisions.

## Acknowledgements

- [EuroSAT](https://github.com/phelber/EuroSAT) land-use dataset and [OSCD](https://rcdaudt.github.io/oscd/) change-detection dataset
- Copernicus Sentinel data (ESA), OpenStreetMap, OpenTopoMap and Esri imagery, Nominatim geocoding

## Course

Developed as the group project for **CSE 327 (Software Engineering)**. Project documents: SRS, presentation and UML diagrams are in the repository root.
