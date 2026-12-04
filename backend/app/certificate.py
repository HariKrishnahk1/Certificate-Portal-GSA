from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app.config import get_settings

ALLOWED_TEMPLATE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".pdf"}
ALLOWED_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "application/pdf",
}

# Maps user-facing font family names to (Regular TTF, Bold TTF)
FONT_CATALOG: Dict[str, Tuple[str, str]] = {
    "Playfair Display": ("PlayfairDisplay-Regular.ttf", "PlayfairDisplay-Regular.ttf"),
    "PT Serif": ("PTSerif-Regular.ttf", "PTSerif-Bold.ttf"),
    "Lora": ("Lora-Regular.ttf", "Lora-Regular.ttf"),
    "Poppins": ("Poppins-Regular.ttf", "Poppins-Bold.ttf"),
    "Lato": ("Lato-Regular.ttf", "Lato-Bold.ttf"),
    "Open Sans": ("OpenSans-Regular.ttf", "OpenSans-Regular.ttf"),
    "Great Vibes": ("GreatVibes-Regular.ttf", "GreatVibes-Regular.ttf"),
}

_registered_reportlab_fonts: set[str] = set()


class CertificateError(Exception):
    """Raised when template validation or certificate rendering fails."""


def _resolve_font(font_family: str, font_weight: str) -> Tuple[str, Path]:
    settings = get_settings()
    pair = FONT_CATALOG.get(font_family) or FONT_CATALOG["Playfair Display"]
    filename = pair[1] if font_weight == "bold" else pair[0]
    font_path = settings.fonts_dir / filename
    if not font_path.exists():
        # Fallback to any bundled font in fonts_dir
        for candidate in settings.fonts_dir.glob("*.ttf"):
            font_path = candidate
            filename = candidate.name
            break
    if not font_path.exists():
        raise CertificateError("No TrueType fonts found on server.")

    rl_name = f"CertFont_{filename.replace('.', '_')}"
    if rl_name not in _registered_reportlab_fonts:
        pdfmetrics.registerFont(TTFont(rl_name, str(font_path)))
        _registered_reportlab_fonts.add(rl_name)

    return rl_name, font_path


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    cleaned = (hex_color or "#1e293b").lstrip("#")
    if len(cleaned) != 6:
        return (30, 41, 59)
    return tuple(int(cleaned[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def inspect_template(file_bytes: bytes, filename: str, content_type: Optional[str]) -> Tuple[str, int, int]:
    """
    Validates uploaded certificate template (PNG, JPG, JPEG, PDF) using actual file bytes.
    Returns (normalized_mime_type, width, height) in canonical template coordinate space.
    """
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_TEMPLATE_EXTENSIONS:
        raise CertificateError(
            "Unsupported template format. Allowed formats: PNG, JPG, JPEG, PDF."
        )

    if content_type and content_type.lower() not in ALLOWED_MIME_TYPES and content_type != "application/octet-stream":
        raise CertificateError(f"Unsupported MIME type: {content_type}")

    if ext == ".pdf" or file_bytes[:4] == b"%PDF":
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            if not reader.pages:
                raise CertificateError("Uploaded PDF has no pages.")
            page = reader.pages[0]
            width = int(round(float(page.mediabox.width)))
            height = int(round(float(page.mediabox.height)))
            if width <= 0 or height <= 0:
                raise CertificateError("Invalid PDF page dimensions.")
            return "application/pdf", width, height
        except CertificateError:
            raise
        except Exception as exc:
            raise CertificateError(f"Invalid or corrupted PDF template: {exc}") from exc

    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(file_bytes)) as img:
            width, height = img.size
            fmt = (img.format or "").upper()
            if fmt == "PNG":
                mime = "image/png"
            elif fmt in ("JPEG", "JPG"):
                mime = "image/jpeg"
            else:
                raise CertificateError(
                    "Uploaded image must be a valid PNG or JPG/JPEG file."
                )
            if width < 100 or height < 100:
                raise CertificateError(
                    "Certificate template dimensions must be at least 100x100."
                )
            return mime, int(width), int(height)
    except CertificateError:
        raise
    except Exception as exc:
        raise CertificateError(f"Invalid or corrupted image template: {exc}") from exc


def template_to_preview_png(
    template_bytes: bytes,
    template_mime: str,
    max_width: int = 1600,
) -> bytes:
    """Returns a PNG preview of the raw template (handles both image and PDF templates)."""
    if template_mime == "application/pdf":
        pdf = pdfium.PdfDocument(template_bytes)
        try:
            page = pdf[0]
            page_w = page.get_width()
            scale = min(2.5, max(1.0, max_width / max(page_w, 1.0)))
            bitmap = page.render(scale=scale)
            pil_image = bitmap.to_pil().convert("RGB")
        finally:
            pdf.close()
    else:
        with Image.open(io.BytesIO(template_bytes)) as img:
            pil_image = img.convert("RGB")

    out = io.BytesIO()
    pil_image.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _fit_font_size_pillow(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_path: Path,
    base_size: int,
    max_width: float,
) -> Tuple[ImageFont.FreeTypeFont, int]:
    size = max(8, int(base_size))
    font = ImageFont.truetype(str(font_path), size)
    if max_width <= 20:
        return font, size

    while size > 10:
        bbox = draw.textbbox((0, 0), text, font=font)
        text_w = bbox[2] - bbox[0]
        if text_w <= max_width:
            break
        size = max(10, int(size * 0.92))
        font = ImageFont.truetype(str(font_path), size)
        if size == 10:
            break
    return font, size


def _fit_font_size_reportlab(
    text: str,
    rl_font_name: str,
    base_size: int,
    max_width: float,
) -> float:
    size = float(max(8, base_size))
    if max_width <= 20:
        return size

    while size > 10.0:
        text_w = pdfmetrics.stringWidth(text, rl_font_name, size)
        if text_w <= max_width:
            break
        size = max(10.0, size * 0.92)
        if size == 10.0:
            break
    return size


def render_certificate_preview_png(
    template_bytes: bytes,
    template_mime: str,
    template_width: int,
    template_height: int,
    student_name: str,
    name_position_x: float,
    name_position_y: float,
    name_box_width: float,
    font_size: int,
    font_family: str,
    font_weight: str,
    font_color: str,
    text_alignment: str,
    max_output_width: int = 1600,
) -> bytes:
    """
    Renders a crisp PNG preview of the certificate with the student's name placed
    at the exact configured coordinates and styling.
    """
    _, font_path = _resolve_font(font_family, font_weight)
    rgb = _hex_to_rgb(font_color)

    if template_mime == "application/pdf":
        # Render PDF page 1 cleanly at exact or scaled resolution, then scale coordinates consistently
        pdf = pdfium.PdfDocument(template_bytes)
        try:
            page = pdf[0]
            render_scale = min(2.0, max(1.0, max_output_width / max(float(template_width), 1.0)))
            bitmap = page.render(scale=render_scale)
            img = bitmap.to_pil().convert("RGBA")
        finally:
            pdf.close()
        coord_scale = img.width / max(float(template_width), 1.0)
    else:
        with Image.open(io.BytesIO(template_bytes)) as raw_img:
            img = raw_img.convert("RGBA")
        coord_scale = 1.0

    draw = ImageDraw.Draw(img)
    scaled_x = name_position_x * coord_scale
    scaled_y = name_position_y * coord_scale
    scaled_box_w = name_box_width * coord_scale
    scaled_font_size = max(8, int(round(font_size * coord_scale)))

    font, actual_size = _fit_font_size_pillow(
        draw, student_name, font_path, scaled_font_size, scaled_box_w
    )

    # Simulate bold stroke slightly when the chosen font only has a Regular TTF
    pair = FONT_CATALOG.get(font_family) or FONT_CATALOG["Playfair Display"]
    needs_synthetic_bold = font_weight == "bold" and pair[0] == pair[1]
    stroke_w = max(1, int(round(actual_size * 0.02))) if needs_synthetic_bold else 0

    if text_alignment == "left":
        tx = scaled_x
        anchor = "lt"
    elif text_alignment == "right":
        tx = scaled_x + scaled_box_w
        anchor = "rt"
    else:
        tx = scaled_x + scaled_box_w / 2.0
        anchor = "mt"

    # Small vertical offset to match CSS line-height ~1.2 visual centering
    ty = scaled_y + actual_size * 0.06
    draw.text(
        (tx, ty),
        student_name,
        font=font,
        fill=(*rgb, 255),
        anchor=anchor,
        stroke_width=stroke_w,
        stroke_fill=(*rgb, 255) if stroke_w else None,
    )

    if img.width > max_output_width:
        ratio = max_output_width / float(img.width)
        img = img.resize(
            (max_output_width, max(1, int(round(img.height * ratio)))),
            Image.Resampling.LANCZOS,
        )

    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()


def generate_certificate_pdf(
    template_bytes: bytes,
    template_mime: str,
    template_width: int,
    template_height: int,
    student_name: str,
    name_position_x: float,
    name_position_y: float,
    name_box_width: float,
    font_size: int,
    font_family: str,
    font_weight: str,
    font_color: str,
    text_alignment: str,
) -> bytes:
    """
    Generates a high-quality PDF certificate preserving original template dimensions,
    proportions, and quality, with crisp vector text placed at the exact configured position.
    """
    rl_font_name, _ = _resolve_font(font_family, font_weight)
    r, g, b = [c / 255.0 for c in _hex_to_rgb(font_color)]

    actual_size = _fit_font_size_reportlab(
        student_name, rl_font_name, font_size, name_box_width
    )

    # Calculate ReportLab bottom-up baseline Y from top-down editor Y
    ascent = (pdfmetrics.getAscent(rl_font_name) / 1000.0) * actual_size
    if ascent <= 0:
        ascent = actual_size * 0.78
    baseline_from_top = name_position_y + ascent + (actual_size * 0.08)
    rl_y = float(template_height) - baseline_from_top

    def _draw_text_on_canvas(c: canvas.Canvas) -> None:
        c.setFont(rl_font_name, actual_size)
        c.setFillColorRGB(r, g, b)

        pair = FONT_CATALOG.get(font_family) or FONT_CATALOG["Playfair Display"]
        needs_synthetic_bold = font_weight == "bold" and pair[0] == pair[1]
        if needs_synthetic_bold:
            c.setStrokeColorRGB(r, g, b)
            c.setLineWidth(max(0.4, actual_size * 0.025))
            # Render mode 2 = Fill then Stroke for subtle synthetic bold
            c._code.append("2 Tr")

        if text_alignment == "left":
            c.drawString(name_position_x, rl_y, student_name)
        elif text_alignment == "right":
            c.drawRightString(name_position_x + name_box_width, rl_y, student_name)
        else:
            c.drawCentredString(
                name_position_x + (name_box_width / 2.0), rl_y, student_name
            )

        if needs_synthetic_bold:
            c._code.append("0 Tr")

    if template_mime == "application/pdf":
        # Create transparent text overlay PDF of exact page size and merge onto original PDF
        overlay_buf = io.BytesIO()
        c = canvas.Canvas(
            overlay_buf, pagesize=(float(template_width), float(template_height))
        )
        _draw_text_on_canvas(c)
        c.save()
        overlay_buf.seek(0)

        base_reader = PdfReader(io.BytesIO(template_bytes))
        overlay_reader = PdfReader(overlay_buf)
        writer = PdfWriter(clone_from=base_reader)
        writer.pages[0].merge_page(overlay_reader.pages[0])

        pdf_out = io.BytesIO()
        writer.write(pdf_out)
        return pdf_out.getvalue()

    # Image template (PNG/JPG/JPEG): preserve original pixel dimensions as PDF points
    pdf_out = io.BytesIO()
    with Image.open(io.BytesIO(template_bytes)) as img:
        if img.mode in ("RGBA", "P"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            rgba = img.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[3])
            img_for_pdf = bg
        else:
            img_for_pdf = img.convert("RGB")

        img_buf = io.BytesIO()
        img_for_pdf.save(img_buf, format="PNG")
        img_buf.seek(0)

    c = canvas.Canvas(
        pdf_out, pagesize=(float(template_width), float(template_height))
    )
    c.drawImage(
        ImageReader(img_buf),
        0,
        0,
        width=float(template_width),
        height=float(template_height),
        preserveAspectRatio=False,
    )
    _draw_text_on_canvas(c)
    c.save()
    return pdf_out.getvalue()


def build_descriptive_filename(issued_by: str, student_name: str) -> str:
    def _clean(val: str) -> str:
        sanitized = re.sub(r"[^A-Za-z0-9]+", "_", (val or "").strip())
        return sanitized.strip("_") or "Unknown"

    return f"{_clean(issued_by)}_{_clean(student_name)}_Certificate.pdf"


def create_certificates_zip(items: List[Tuple[str, bytes]]) -> bytes:
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        used_names: set[str] = set()
        for filename, pdf_bytes in items:
            target_name = filename
            idx = 2
            while target_name in used_names:
                stem = filename[:-4] if filename.lower().endswith(".pdf") else filename
                target_name = f"{stem}_{idx}.pdf"
                idx += 1
            used_names.add(target_name)
            zf.writestr(target_name, pdf_bytes)
    return zip_buf.getvalue()
