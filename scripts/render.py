"""Render a NotebookLM PDF into Instagram carousel slides.

Output: a list of JPEGs sized to config.slide (default 1080x1350), with a
generated cover slide followed by one slide per PDF page, capped at
config.render.max_slides (Instagram's carousel limit is 10).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

import fitz  # PyMuPDF
from PIL import Image, ImageDraw, ImageFont

FONT_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


@dataclass
class RenderResult:
    slide_paths: list[str]
    full_text: str
    title: str


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size=size)


def _wrap_to_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        trial = " ".join(current + [word])
        if draw.textlength(trial, font=font) <= max_width or not current:
            current.append(word)
        else:
            lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    return lines


def _derive_title(pdf_name: str, first_page_text: str) -> str:
    stem = os.path.splitext(os.path.basename(pdf_name))[0]
    stem = re.sub(r"[_-]+", " ", stem).strip()
    for line in first_page_text.splitlines():
        line = line.strip()
        if 4 <= len(line) <= 80 and not line.lower().startswith(("page ", "figure ")):
            return line
    return stem or "NotebookLM Digest"


def _render_cover(title: str, cfg: dict, out_path: str) -> None:
    slide_cfg = cfg["slide"]
    cover_cfg = cfg["cover"]
    W, H = slide_cfg["width"], slide_cfg["height"]

    img = Image.new("RGB", (W, H), cover_cfg["bg_color"])
    draw = ImageDraw.Draw(img)

    # Accent bar
    bar_h = 12
    draw.rectangle([(0, H - 180), (W, H - 180 + bar_h)], fill=cover_cfg["accent_color"])

    # Title
    title_font = _font(FONT_BOLD, 84)
    max_title_width = W - 200
    lines = _wrap_to_width(draw, title, title_font, max_title_width)
    # Shrink if too tall
    while len(lines) > 5 and title_font.size > 48:
        title_font = _font(FONT_BOLD, title_font.size - 6)
        lines = _wrap_to_width(draw, title, title_font, max_title_width)

    line_h = int(title_font.size * 1.15)
    total_h = line_h * len(lines)
    y = (H - total_h) // 2 - 80
    for line in lines:
        draw.text((100, y), line, font=title_font, fill=cover_cfg["text_color"])
        y += line_h

    # Brand label
    label_font = _font(FONT_BOLD, 34)
    draw.text((100, H - 160), cfg["brand_name"].upper(), font=label_font, fill=cover_cfg["accent_color"])

    # Handle footer
    handle_font = _font(FONT_REGULAR, 28)
    draw.text((100, H - 110), cfg["handle"], font=handle_font, fill=cover_cfg["footer_color"])

    # Swipe hint
    hint_font = _font(FONT_REGULAR, 26)
    hint = "SWIPE \u2192"
    hint_w = draw.textlength(hint, font=hint_font)
    draw.text((W - 100 - hint_w, H - 110), hint, font=hint_font, fill=cover_cfg["footer_color"])

    img.save(out_path, "JPEG", quality=92)


def _render_page(page: fitz.Page, cfg: dict, out_path: str) -> None:
    slide_cfg = cfg["slide"]
    W, H = slide_cfg["width"], slide_cfg["height"]
    margin = slide_cfg["page_margin"]

    dpi = cfg["render"]["pdf_dpi"]
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    page_img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    inner_w = W - 2 * margin
    inner_h = H - 2 * margin
    ratio = min(inner_w / page_img.width, inner_h / page_img.height)
    new_size = (max(1, int(page_img.width * ratio)), max(1, int(page_img.height * ratio)))
    page_img = page_img.resize(new_size, Image.LANCZOS)

    canvas = Image.new("RGB", (W, H), slide_cfg["page_bg"])
    x = (W - new_size[0]) // 2
    y = (H - new_size[1]) // 2
    canvas.paste(page_img, (x, y))
    canvas.save(out_path, "JPEG", quality=92)


def render_pdf(pdf_path: str, out_dir: str, cfg: dict) -> RenderResult:
    os.makedirs(out_dir, exist_ok=True)
    doc = fitz.open(pdf_path)

    full_text_parts: list[str] = []
    for page in doc:
        full_text_parts.append(page.get_text("text"))
    full_text = "\n\n".join(full_text_parts).strip()

    first_page_text = full_text_parts[0] if full_text_parts else ""
    title = _derive_title(pdf_path, first_page_text)

    max_slides = cfg["render"]["max_slides"]
    page_budget = max(1, max_slides - 1)  # reserve one for cover

    slide_paths: list[str] = []

    cover_path = os.path.join(out_dir, "01_cover.jpg")
    _render_cover(title, cfg, cover_path)
    slide_paths.append(cover_path)

    for i, page in enumerate(doc):
        if i >= page_budget:
            break
        out_path = os.path.join(out_dir, f"{i + 2:02d}_page.jpg")
        _render_page(page, cfg, out_path)
        slide_paths.append(out_path)

    doc.close()
    return RenderResult(slide_paths=slide_paths, full_text=full_text, title=title)


__all__ = ["render_pdf", "RenderResult"]
