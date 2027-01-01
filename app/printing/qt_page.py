"""Paint generated Bingo SVG shapes with native Qt text instead of glyph outlines."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from PySide6.QtCore import QByteArray, QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QPainter
from PySide6.QtSvg import QSvgRenderer

_NS = '{http://www.w3.org/2000/svg}'
ET.register_namespace('', _NS[1:-1])
_TRANSLATE = re.compile(r'translate\(\s*([-\d.]+)[,\s]+([-\d.]+)\s*\)')

def prepare_print_fonts() -> None:
    """Ensure installed Windows fonts are also visible to Qt's headless backend.

    Qt 6.8 Windows offscreen uses FreeType and may start with an empty font
    directory (Qt wheels ship no standard fonts). Register real installed
    font files, not in-memory fonts or last-resort glyphs: PDF embedding
    requires a physical font face. Native Windows normally already sees Arial.
    """
    if sys.platform != "win32" or QFontDatabase.hasFamily("Arial"):
        return
    fonts_dir = Path(os.environ.get("WINDIR", os.environ.get("SystemRoot", r"C:\Windows"))) / "Fonts"
    for name in ("arial.ttf", "arialbd.ttf", "arialbi.ttf", "ariali.ttf", "ariblk.ttf"):
        font_file = fonts_dir / name
        if font_file.is_file():
            QFontDatabase.addApplicationFont(str(font_file))
    if not QFontDatabase.hasFamily("Arial"):
        raise RuntimeError("No se encontró la fuente Arial de Windows para imprimir cartones")


def paint_svg_page(svg: str, painter: QPainter, renderer_type=QSvgRenderer) -> None:
    """Render the same generated page, keeping font glyphs embedded as text in PDF.

    The internal renderer emits only translated groups and direct text nodes.
    Unknown SVG constructs fall back to the original Qt SVG painter.
    """
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as exc:
        raise RuntimeError("SVG A4 inválido") from exc
    _, _, width, height = map(float, root.attrib['viewBox'].split())
    texts = []
    for group in root.iter(_NS + 'g'):
        match = _TRANSLATE.fullmatch(group.get('transform', ''))
        if match is None or any(child.tag == _NS+'g' for child in group):
            renderer = renderer_type(QByteArray(svg.encode('utf-8')))
            if not renderer.isValid(): raise RuntimeError('SVG A4 inválido')
            renderer.render(painter)
            return
        x, y = map(float, match.groups())
        for child in list(group):
            if child.tag == _NS+'text':
                texts.append((x, y, child.attrib, child.text or ''))
                group.remove(child)
    # Preserve the existing default SVG renderer stretch-to-device geometry.
    if not texts or any(t.tag == _NS+'text' for t in root.iter()):
        renderer = renderer_type(QByteArray(svg.encode('utf-8')))
        if not renderer.isValid(): raise RuntimeError('SVG A4 inválido')
        renderer.render(painter)
        return
    renderer = renderer_type(QByteArray(ET.tostring(root, encoding='utf-8')))
    if not renderer.isValid(): raise RuntimeError('SVG A4 inválido')
    target = QRectF(painter.viewport())
    renderer.render(painter, target)
    painter.save()
    try:
        painter.translate(target.x(), target.y())
        painter.scale(target.width()/width, target.height()/height)
        # Use high-resolution logical fonts, then scale their positions/sizes back.
        # QPainter embeds the actual glyphs once per font in the output PDF.
        painter.scale(.1, .1)
        fonts = {}
        for gx, gy, style, value in texts:
            key = (style.get('font-family', 'Arial'), style['font-size'], style.get('font-weight','400'))
            if key not in fonts:
                family,size,weight = key
                font = QFont(); font.setFamilies([a.strip() for a in family.split(',')]); font.setPixelSize(round(float(size)*10))
                font.setWeight(QFont.Weight.Black if weight == '900' else QFont.Weight.Bold if weight in ('bold','700','800') else QFont.Weight.Normal)
                fonts[key] = font, QFontMetricsF(font, painter.device())
            font, metrics = fonts[key]
            x = (gx + float(style['x']))*10; y = (gy + float(style['y']))*10
            anchor = style.get('text-anchor')
            if anchor == 'middle': x -= metrics.horizontalAdvance(value)/2
            elif anchor == 'end': x -= metrics.horizontalAdvance(value)
            painter.setFont(font); painter.setPen(QColor(style.get('fill','#000000')))
            painter.drawText(QPointF(x, y), value)
    finally:
        painter.restore()
