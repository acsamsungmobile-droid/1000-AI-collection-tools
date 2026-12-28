"""Draw text captions into a transparent PNG with Qt.

A PNG overlay works with every ffmpeg build and gives real Hindi/Urdu
letter shaping, because Qt uses HarfBuzz for the text layout.
"""

from __future__ import annotations

import os

from . import paths

_family_cache: dict[str, str] = {}


def _font_family(devanagari: bool) -> str:
    """Load the bundled fonts and return the family name to use."""
    key = "deva" if devanagari else "latin"
    if key in _family_cache:
        return _family_cache[key]
    from PySide6.QtGui import QFontDatabase

    assets = os.path.join(paths.resource_root(), "assets")
    names = ["NotoSansDevanagari.ttf"] if devanagari else ["DejaVuSans-Bold.ttf", "DejaVuSans.ttf"]
    for name in names:
        path = os.path.join(assets, name)
        if os.path.isfile(path):
            families = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(path))
            if families:
                _family_cache[key] = families[0]
                return families[0]
    fallback = "Nirmala UI" if devanagari else "Arial"
    _family_cache[key] = fallback
    return fallback


def _wrapped_height(metrics, body: str, rect_w: int) -> int:
    from PySide6.QtCore import Qt

    rect = metrics.boundingRect(0, 0, rect_w, 100000, int(Qt.AlignLeft | Qt.TextWordWrap), body)
    return max(metrics.height(), rect.height())


def render_caption(text: dict, width: int, height: int, out_png: str) -> bool:
    """Write one caption PNG. Returns True on success."""
    body = str(text.get("text", "")).strip()
    if not body or width < 16 or height < 16:
        return False
    try:
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QImage, QPainter
    except Exception:
        return False
    if QGuiApplication.instance() is None:
        return False

    devanagari = any("\u0900" <= ch <= "\u097f" for ch in body) or any("\u0600" <= ch <= "\u06ff" for ch in body)
    family = _font_family(devanagari)
    size_pct = max(2.0, min(30.0, float(text.get("size", 5.5) or 5.5)))
    pixel_size = max(12, int(height * size_pct / 100.0))

    font = QFont(family)
    font.setPixelSize(pixel_size)
    font.setBold(True)
    font.setStyleStrategy(QFont.PreferAntialias)

    image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.TextAntialiasing, True)
    painter.setFont(font)

    metrics = QFontMetrics(font)
    margin = int(width * 0.06)
    rect_w = max(50, width - 2 * margin)
    text_h = _wrapped_height(metrics, body, rect_w)
    pad_x = int(pixel_size * 0.55)
    pad_y = int(pixel_size * 0.38)
    box_w = min(rect_w + 2 * pad_x, width - 2 * margin)
    box_h = text_h + 2 * pad_y

    position = str(text.get("position", "Bottom"))
    if position == "Top":
        top = int(height * 0.06)
    elif position == "Middle":
        top = max(0, (height - box_h) // 2)
    else:
        top = max(0, height - box_h - int(height * 0.08))
    left = (width - box_w) // 2

    if bool(text.get("box", True)):
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 120))
        radius = max(8, pixel_size // 3)
        painter.drawRoundedRect(QRectF(left, top, box_w, box_h), radius, radius)

    text_rect = QRectF(left + pad_x, top + pad_y, rect_w, text_h)
    flags = int(Qt.AlignHCenter | Qt.TextWordWrap | Qt.AlignTop)
    color = str(text.get("color", "white")) or "white"
    outline = max(1, pixel_size // 14)
    painter.setPen(QColor(0, 0, 0, 230))
    for dx, dy in ((-outline, 0), (outline, 0), (0, -outline), (0, outline),
                   (-outline, -outline), (outline, outline), (-outline, outline), (outline, -outline)):
        painter.drawText(text_rect.translated(dx, dy), flags, body)
    painter.setPen(QColor(color))
    painter.drawText(text_rect, flags, body)
    painter.end()

    try:
        image.save(out_png, "PNG")
    except Exception:
        return False
    return os.path.isfile(out_png) and os.path.getsize(out_png) > 0
