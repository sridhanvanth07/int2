"""Build a new, validated PDF containing only confirmed review values."""

from html import escape
from io import BytesIO
from pathlib import Path
import threading
from uuid import uuid4

import pymupdf
import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.core.config import settings
from app.schemas.review import ReviewState
from app.services.pdf_generation.exceptions import PDFGenerationError, PDFNotConfirmedError


_FONT_LOCK = threading.Lock()
_PDF_BUILD_LOCK = threading.Lock()


class ReviewPDFGenerationService:
    """Generate Unicode-aware PDFs in memory without saving customer content."""

    def __init__(self, *, font_path: str | Path | None = None) -> None:
        self.font_path = Path(font_path or settings.pdf_unicode_font_path) if (
            font_path or settings.pdf_unicode_font_path
        ) else None

    def generate(self, review: ReviewState) -> bytes:
        if not review.confirmed:
            raise PDFNotConfirmedError("Review must be confirmed before generating a PDF")
        if any(not field.reviewed for field in review.fields):
            raise PDFNotConfirmedError("Every review field must be reviewed before generating a PDF")
        content_fields = [
            (field.original_label or field.semantic_key, field.current_value)
            for field in review.fields
            if field.current_value is not None and field.current_value.strip()
        ]
        font_faces = self._register_fonts()
        font_name = font_faces[0][0]

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ReviewTitle", parent=styles["Title"], fontName=font_name,
            fontSize=19, leading=24, textColor=colors.HexColor("#17324D"),
            alignment=TA_LEFT, spaceAfter=12 * mm, shaping=1,
        )
        label_style = ParagraphStyle(
            "ReviewLabel", parent=styles["Normal"], fontName=font_name,
            fontSize=10, leading=14, textColor=colors.HexColor("#435466"),
            keepWithNext=True, spaceBefore=3 * mm, spaceAfter=1 * mm, shaping=1,
        )
        value_style = ParagraphStyle(
            "ReviewValue", parent=styles["BodyText"], fontName=font_name,
            fontSize=11, leading=16, textColor=colors.HexColor("#111827"),
            wordWrap="CJK", splitLongWords=True, spaceAfter=4 * mm, shaping=1,
        )
        story = [Paragraph(self._font_markup("Confirmed Information", font_faces), title_style)]
        for label, value in content_fields:
            story.append(Paragraph(self._font_markup(label, font_faces), label_style))
            story.append(Paragraph(self._font_markup(value or "", font_faces), value_style))

        output = BytesIO()
        try:
            with _PDF_BUILD_LOCK:
                document = SimpleDocTemplate(
                    output,
                    pagesize=A4,
                    rightMargin=22 * mm,
                    leftMargin=22 * mm,
                    topMargin=20 * mm,
                    bottomMargin=20 * mm,
                    title="Confirmed Information",
                    author="Interactive Bank Kiosk",
                )
                document.build(story)
                pdf_bytes = output.getvalue()
                self._validate_pdf(pdf_bytes)
                return pdf_bytes
        except PDFGenerationError:
            raise
        except Exception:
            raise PDFGenerationError("The confirmed information PDF could not be generated") from None

    def _register_fonts(self) -> list[tuple[str, object]]:
        defaults = [
            Path("C:/Windows/Fonts/Nirmala.ttc"),
            Path("C:/Windows/Fonts/msyh.ttc"),
            Path("C:/Windows/Fonts/simsun.ttc"),
            Path("/usr/share/fonts/truetype/noto/NotoSansTamil-Regular.ttf"),
            Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
            Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
            Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
            Path(reportlab.__file__).parent / "fonts" / "Vera.ttf",
        ]
        if self.font_path is not None and not self.font_path.is_file():
            raise PDFGenerationError("The configured Unicode font path is unavailable")
        candidates = ([self.font_path] if self.font_path else []) + defaults
        candidates = list(dict.fromkeys(path for path in candidates if path is not None))
        existing = [path for path in candidates if path is not None and path.is_file()]
        if not existing:
            raise PDFGenerationError(
                "No Unicode TrueType font is available; configure PDF_UNICODE_FONT_PATH"
            )

        faces: list[tuple[str, object]] = []
        for path in existing:
            name = f"ReviewUnicode-{abs(hash(str(path.resolve())))}"
            try:
                with _FONT_LOCK:
                    if name not in pdfmetrics.getRegisteredFontNames():
                        pdfmetrics.registerFont(TTFont(name, str(path), subfontIndex=0))
                faces.append((name, pdfmetrics.getFont(name).face))
            except Exception:
                if self.font_path is not None and path == self.font_path:
                    raise PDFGenerationError(
                        "The configured Unicode font could not be loaded"
                    ) from None
                continue
        if not faces:
            raise PDFGenerationError("No usable Unicode TrueType font could be loaded")
        return faces

    @staticmethod
    def _font_markup(value: str, faces: list[tuple[str, object]]) -> str:
        output: list[str] = []
        run_text: list[str] = []
        run_font: str | None = None

        def flush() -> None:
            if run_text and run_font:
                output.append(f'<font name="{run_font}">{escape("".join(run_text))}</font>')
                run_text.clear()

        for char in value:
            if char in "\r\n":
                flush()
                if char == "\n":
                    output.append("<br/>")
                run_font = None
                continue
            if char.isspace():
                selected = faces[0][0]
            else:
                selected = next(
                    (name for name, face in faces if ord(char) in face.charWidths), None
                )
            if selected is None:
                raise PDFGenerationError(
                    "No configured Unicode font contains every character in the confirmed review"
                )
            if run_font is not None and selected != run_font:
                flush()
            run_font = selected
            run_text.append(char)
        flush()
        return "".join(output) or " "

    @staticmethod
    def _validate_pdf(payload: bytes) -> None:
        if not payload.startswith(b"%PDF-"):
            raise PDFGenerationError("Generated content is not a PDF")
        try:
            with pymupdf.open(stream=payload, filetype="pdf") as document:
                if not document.is_pdf or document.page_count < 1:
                    raise PDFGenerationError("Generated PDF failed validation")
        except PDFGenerationError:
            raise
        except Exception:
            raise PDFGenerationError("Generated PDF failed validation") from None
