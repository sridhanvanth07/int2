"""Lazy, reusable PaddleOCR engines with language-specific recognition models."""

from dataclasses import dataclass
import threading
from typing import Any, Callable, Literal

from app.services.ocr.exceptions import OCRInitializationError

OCRLanguage = Literal["en", "ta", "hi"]


@dataclass(frozen=True)
class PaddleOCRProfile:
    language: OCRLanguage
    detector_model: str
    recognizer_model: str


LANGUAGE_PROFILES: dict[OCRLanguage, PaddleOCRProfile] = {
    "en": PaddleOCRProfile(
        language="en",
        detector_model="PP-OCRv5_mobile_det",
        recognizer_model="PP-OCRv5_mobile_rec",
    ),
    "ta": PaddleOCRProfile(
        language="ta",
        detector_model="PP-OCRv5_mobile_det",
        recognizer_model="ta_PP-OCRv5_mobile_rec",
    ),
    "hi": PaddleOCRProfile(
        language="hi",
        detector_model="PP-OCRv5_mobile_det",
        recognizer_model="devanagari_PP-OCRv5_mobile_rec",
    ),
}


@dataclass
class EngineHandle:
    engine: Any
    inference_lock: threading.RLock


EngineFactory = Callable[[PaddleOCRProfile], Any]


def _create_paddle_engine(profile: PaddleOCRProfile) -> Any:
    """Import PaddleOCR only when requested, then configure local CPU PP-OCRv5."""
    try:
        from paddleocr import PaddleOCR

        return PaddleOCR(
            text_detection_model_name=profile.detector_model,
            text_recognition_model_name=profile.recognizer_model,
            text_rec_score_thresh=0.0,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            device="cpu",
        )
    except Exception:
        # Paddle/PaddleX exceptions may contain local model paths; keep them out of service errors.
        raise OCRInitializationError(
            f"PaddleOCR could not initialize the configured {profile.language} model"
        ) from None


class PaddleOCREngineRegistry:
    """Create each language engine once and reuse it for subsequent pages."""

    def __init__(self, engine_factory: EngineFactory | None = None) -> None:
        self._engine_factory = engine_factory or _create_paddle_engine
        self._engines: dict[OCRLanguage, EngineHandle] = {}
        self._lock = threading.RLock()

    def get(self, language: str) -> EngineHandle:
        try:
            profile = LANGUAGE_PROFILES[language]  # type: ignore[index]
        except (KeyError, TypeError):
            raise OCRInitializationError("The requested OCR language is not supported") from None
        with self._lock:
            handle = self._engines.get(profile.language)
            if handle is not None:
                return handle
            try:
                engine = self._engine_factory(profile)
            except OCRInitializationError:
                raise
            except Exception:
                raise OCRInitializationError(
                    f"PaddleOCR could not initialize the configured {profile.language} model"
                ) from None
            handle = EngineHandle(engine=engine, inference_lock=threading.RLock())
            self._engines[profile.language] = handle
            return handle


default_engine_registry = PaddleOCREngineRegistry()
