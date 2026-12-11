# Interactive Bank Kiosk

A modular local kiosk project. The backend includes temporary document ingestion, OCR, generic information extraction, evidence review, customer confirmation, and generation of a new PDF from confirmed information. It does not fill existing banking forms or execute transactions.

## Technology stack

- Backend: Python 3.11+, FastAPI, Uvicorn, Pydantic v2, HTTPX, Pytest, PyMuPDF, ReportLab, Pillow, OpenCV, PaddleOCR, PaddlePaddle
- Frontend: React, TypeScript, Vite, Tailwind CSS v4, Lucide React, React Router
- Development: Python virtual environment, npm, Git

## Architecture overview

The backend separates HTTP routes, configuration, schemas, generic extraction, evidence verification, document validation, PDF inspection/rendering/generation, temporary session and review storage, local image preprocessing, PaddleOCR recognition, geometry-based text organization, and customer review. Review state is session-scoped and expires with the source session. The frontend remains a minimal React application; no frontend workflow is included in this phase.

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

## Document ingestion defaults

Backend defaults are configured in `backend/app/core/config.py` and can be overridden in `backend/.env`:

- Maximum upload size: 10 MiB
- Maximum decoded image size: 40 million pixels
- Maximum PDF pages: 30
- PDF rendering resolution: 150 DPI
- Maximum rendered page size: 40 million pixels
- Temporary session lifetime: 30 minutes
- Temporary storage: the operating system temporary directory under `interactive-bank-kiosk`
- Image preprocessing maximum edge: 2,400 pixels; smaller images are not enlarged

The original image/PDF and rendered PDF pages are stored only in each isolated temporary session directory. Session metadata contains document structure and safe filename metadata, not document bytes or absolute paths. Call `TemporaryDocumentSessionStore.cleanup_expired_sessions()` to remove expired sessions; expired sessions are also deleted when accessed. The preprocessing pipeline returns PNG bytes in memory and does not write a processed copy to the session. It reports advisory brightness, contrast, sharpness, noise, and resolution metrics; thresholds can be adjusted with `PREPROCESSING_*` settings. Thresholding is opt-in. Preprocessing is not OCR and does not detect or recognize text.

## Local OCR and text organization

Phase 6 provides a lazy, reusable CPU PaddleOCR registry with explicit PP-OCRv5 mobile model profiles: English uses `PP-OCRv5_mobile_rec`, Tamil uses `ta_PP-OCRv5_mobile_rec`, and Hindi uses `devanagari_PP-OCRv5_mobile_rec`. All use the shared `PP-OCRv5_mobile_det` detector. PaddleOCR 3.8.0 is paired with PaddlePaddle 3.2.0; PaddleX selects `opencv-contrib-python` 4.10.0.84, which replaces the Phase 5 headless wheel because both distributions provide the same `cv2` module. PaddleOCR is initialized once per language on first use; model weights are stored in PaddleX's local model cache. OCR output retains recognizer text, confidence and page-relative boxes, including low-confidence regions. Text organization adds line and block references while keeping the original regions intact.

Unit tests mock PaddleOCR and never download models. To run a separate real local inference check after installing dependencies and allowing model weights to be cached, run `backend/.venv/Scripts/python.exe backend/scripts/verify_paddleocr_inference.py <local-image-path> --language en` from the repository root. The script reports the number of regions and duration without printing recognized document text. Phase 7 exposes document ingestion and integrated OCR/extraction endpoints; Phase 8 adds generic review and confirmed PDF generation.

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

## Information review and confirmed PDF

Phase 8 adds generic review endpoints under `/api/reviews`:

- `POST /api/reviews/{session_id}` creates a review from Phase 7 processing, or returns the existing review without rerunning it. An optional body can select the OCR language, for example `{"language":"ta"}`.
- `GET /api/reviews/{session_id}` retrieves the session's review state.
- `PATCH /api/reviews/{session_id}` updates fields using `{"updates":[{"field_id":"...","value":"...","reviewed":true}]}`. Original extracted values and evidence status remain preserved.
- `POST /api/reviews/{session_id}/confirm` requires `{"confirmed":true}` and all fields to have been reviewed.
- `POST /api/reviews/{session_id}/pdf` returns a new in-memory PDF only after confirmation.

The PDF contains labels and non-empty current values only. It excludes OCR source text, region IDs, confidence scores, and evidence details. Generated PDFs are not stored. Review responses and PDF downloads use `Cache-Control: no-store`. The generator uses ReportLab with Unicode TrueType fonts. Set `PDF_UNICODE_FONT_PATH` when the host's available fonts do not cover the scripts in reviewed values; unsupported glyphs fail clearly instead of being silently replaced.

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
