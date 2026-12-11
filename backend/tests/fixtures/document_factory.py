"""Create small synthetic images and PDFs for document ingestion tests."""

from io import BytesIO

import pymupdf
from PIL import Image


def make_image(format_name: str, size: tuple[int, int] = (32, 24)) -> bytes:
    image = Image.new("RGB", size, color=(40, 90, 160))
    stream = BytesIO()
    image.save(stream, format=format_name)
    return stream.getvalue()


def make_pdf(
    page_sizes: list[tuple[float, float]] | None = None,
    *,
    user_password: str | None = None,
) -> bytes:
    document = pymupdf.open()
    for index, (width, height) in enumerate(page_sizes or [(200, 300)], start=1):
        page = document.new_page(width=width, height=height)
        page.insert_text((20, 30), f"SYNTHETIC PAGE {index}")
    stream = BytesIO()
    save_options = {}
    if user_password is not None:
        save_options = {
            "encryption": pymupdf.PDF_ENCRYPT_AES_256,
            "owner_pw": "synthetic-owner",
            "user_pw": user_password,
        }
    document.save(stream, **save_options)
    document.close()
    return stream.getvalue()
