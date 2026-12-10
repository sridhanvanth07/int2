# Interactive Bank Kiosk

A Phase 0 scaffold for a modular kiosk application. This repository starts a FastAPI backend and a React + TypeScript frontend, with no banking workflow or document-processing functionality implemented yet.

## Technology stack

- Backend: Python 3.11+, FastAPI, Uvicorn, Pydantic v2, HTTPX, Pytest
- Frontend: React, TypeScript, Vite, Tailwind CSS v4, Lucide React, React Router
- Development: Python virtual environment, npm, Git

## Architecture overview

The backend separates HTTP routes, core configuration, schemas, and future service packages. The frontend separates its welcome page, shared components, hooks, API configuration, types, translations, and assets. Phase 0 only includes the health endpoint and a static welcome page.

## Directory structure

```text
document-intelligence/
├── backend/
│   ├── app/
│   │   ├── api/routes/
│   │   ├── core/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── templates/forms/
│   │   ├── utils/
│   │   └── main.py
│   ├── tests/{unit,integration,fixtures}/
│   ├── .env.example
│   ├── .gitignore
│   └── requirements.txt
├── frontend/
│   ├── src/{assets,components,hooks,pages,services,translations,types}/
│   ├── .env.example
│   ├── .gitignore
│   └── package.json
├── docs/{architecture,forms}/
├── .env.example
├── .gitignore
└── README.md
```

## Environment configuration

Copy `.env.example` to `.env` for root-level local values. Backend settings can be copied from `backend/.env.example`; frontend settings can be copied from `frontend/.env.example`. `.env` files are ignored by Git. Set `VITE_API_BASE_URL` to configure the frontend API base URL and `CORS_ORIGINS` to configure the backend development origins.

## Backend setup and startup

From the project root in PowerShell:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --reload
```

The health check is `GET http://127.0.0.1:8000/api/health` and returns `{"status":"ok"}`. OpenAPI docs are at `http://127.0.0.1:8000/docs`.

Run the backend test suite with:

```powershell
backend/.venv/Scripts/python.exe -m pytest backend/tests
```

## Frontend setup and startup

From the project root in PowerShell:

```powershell
Set-Location frontend
npm install
npm run dev
```

Create a production build (which also runs TypeScript project compilation) with:

```powershell
npm run build
```

## Development instructions

Keep API endpoints in `backend/app/api/routes`, shared settings in `backend/app/core`, and future domain services under `backend/app/services`. Keep page-level UI in `frontend/src/pages` and reusable UI in `frontend/src/components`. Add tests under `backend/tests`. Do not commit `.env` files, uploaded personal documents, virtual environments, dependency folders, or generated build artifacts.
