"""Prepare a visual input into base64 for the multimodal agent.

Accepts an image directly, or renders the first page of a PDF to PNG (poppler).
"""
from __future__ import annotations

import base64
import io
import os


def to_image_b64(path: str) -> tuple[str | None, str]:
    """Return (base64, media_type) or (None, '') if unusable."""
    if not path or not os.path.exists(path):
        return None, ""
    ext = path.lower().rsplit(".", 1)[-1]
    if ext in {"png", "jpg", "jpeg", "webp", "gif", "bmp"}:
        with open(path, "rb") as fh:
            return base64.b64encode(fh.read()).decode(), f"image/{'jpeg' if ext in {'jpg','jpeg'} else ext}"
    if ext == "pdf":
        try:
            from pdf2image import convert_from_path

            page = convert_from_path(path, first_page=1, last_page=1, dpi=150)[0]
            buf = io.BytesIO()
            page.save(buf, "PNG")
            return base64.b64encode(buf.getvalue()).decode(), "image/png"
        except Exception:
            return None, ""
    return None, ""


def bytes_to_image_b64(raw: bytes, filename: str) -> tuple[str | None, str]:
    """Same as above but for uploaded bytes (FastAPI UploadFile)."""
    import tempfile

    suffix = os.path.splitext(filename)[1] or ".png"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(raw)
        tmp_path = tmp.name
    try:
        return to_image_b64(tmp_path)
    finally:
        os.unlink(tmp_path)
