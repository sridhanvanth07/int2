"""Minimal environment-backed application settings."""

import os
from pathlib import Path
from tempfile import gettempdir

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


class Settings:
    app_name = os.getenv("APP_NAME", "Interactive Bank Kiosk API")
    cors_origins = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    ]
    ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    ollama_model = os.getenv("OLLAMA_MODEL", "qwen3:4b")
    ollama_timeout_seconds = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
    document_max_upload_bytes = int(
        os.getenv("DOCUMENT_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024))
    )
    document_max_pdf_pages = int(os.getenv("DOCUMENT_MAX_PDF_PAGES", "30"))
    document_render_dpi = int(os.getenv("DOCUMENT_RENDER_DPI", "150"))
    document_session_ttl_seconds = int(
        os.getenv("DOCUMENT_SESSION_TTL_SECONDS", "1800")
    )
    document_temp_dir = Path(
        os.getenv("DOCUMENT_TEMP_DIR", "").strip()
        or Path(gettempdir()) / "interactive-bank-kiosk"
    )
    document_max_image_pixels = int(
        os.getenv("DOCUMENT_MAX_IMAGE_PIXELS", str(40 * 1000 * 1000))
    )
    document_max_rendered_pixels = int(
        os.getenv("DOCUMENT_MAX_RENDERED_PIXELS", str(40 * 1000 * 1000))
    )
    preprocessing_max_dimension = int(os.getenv("PREPROCESSING_MAX_DIMENSION", "2400"))
    preprocessing_min_dimension = int(os.getenv("PREPROCESSING_MIN_DIMENSION", "600"))
    preprocessing_dark_threshold = float(
        os.getenv("PREPROCESSING_DARK_THRESHOLD", "60")
    )
    preprocessing_low_contrast_threshold = float(
        os.getenv("PREPROCESSING_LOW_CONTRAST_THRESHOLD", "35")
    )
    preprocessing_blur_threshold = float(
        os.getenv("PREPROCESSING_BLUR_THRESHOLD", "50")
    )
    preprocessing_noise_threshold = float(
        os.getenv("PREPROCESSING_NOISE_THRESHOLD", "10")
    )
    preprocessing_deskew_min_angle = float(
        os.getenv("PREPROCESSING_DESKEW_MIN_ANGLE", "0.5")
    )
    preprocessing_deskew_max_angle = float(
        os.getenv("PREPROCESSING_DESKEW_MAX_ANGLE", "7")
    )
    pdf_unicode_font_path = os.getenv("PDF_UNICODE_FONT_PATH", "").strip() or None


settings = Settings()
