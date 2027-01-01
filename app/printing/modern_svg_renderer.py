from __future__ import annotations

import base64
from html import escape
from functools import cached_property
from pathlib import Path
from typing import Sequence

from app.cards import BingoCard
from app.printing.layout import A4PrintLayout, PrintStyle
from app.printing.qr import render_qr_svg


def _text(value: object) -> str:
    return escape(str(value))


class ModernA4SvgRenderer:
    """Renderer A4 profesional de FB-BINGO; comparte estilo con el diseñador."""

    def __init__(self, layout: A4PrintLayout | None = None, style: PrintStyle | None = None):
        self.layout = layout or A4PrintLayout()
        self.style = style or PrintStyle()

    def render(self, cards: Sequence[BingoCard], right_cards: Sequence[BingoCard] | None = None, *, duplicate_column: bool = False) -> str:
        if len(cards) != 6:
            raise ValueError("A4 printing requires exactly 6 cards in the left column")
        left = tuple(cards)
        right = left if duplicate_column else (tuple(right_cards) if right_cards is not None else None)
        placements = self.layout.place_cards(left) if right is None else self.layout.place_columns(left, right)
        parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" '
            f'viewBox="0 0 {self.layout.page_width:.2f} {self.layout.page_height:.2f}">',
            f'<rect width="100%" height="100%" fill="{escape(self.style.background_color)}"/>',
        ]
        if cards[0].model.value == "B":
            parts.insert(1, '<!-- MODELO B · metadato interno para verificación -->')
        for placement in placements:
            parts.append(self._card(placement.card, placement.slot.x, placement.slot.y, placement.slot.width, placement.slot.height))
        parts.append('</svg>')
        return '\n'.join(parts)

    def render_card(self, card: BingoCard, *, width: float = 180.0, height: float = 82.0, called_numbers: frozenset[int] | None = None) -> str:
        parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width:.2f}mm" height="{height:.2f}mm" viewBox="0 0 {width:.2f} {height:.2f}">',
            f'<rect width="100%" height="100%" fill="{escape(self.style.background_color)}"/>',
            self._card(card, 0, 0, width, height, called_numbers=called_numbers),
            '</svg>',
        ]
        return '\n'.join(parts)

    def render_columns(self, left_cards: Sequence[BingoCard], right_cards: Sequence[BingoCard] | None = None, *, duplicate_column: bool = False) -> str:
        return self.render(left_cards, right_cards, duplicate_column=duplicate_column)

    def save(self, cards: Sequence[BingoCard], path: str | Path, right_cards: Sequence[BingoCard] | None = None, *, duplicate_column: bool = False) -> Path:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(self.render(cards, right_cards, duplicate_column=duplicate_column), encoding="utf-8")
        return destination

    @cached_property
    def _logo_href(self) -> str | None:
        if not self.style.logo_path:
            return None
        path = Path(self.style.logo_path)
        if not path.is_file():
            return None
        mime = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}.get(path.suffix.lower())
        if not mime:
            return None
        encoded = base64.b64encode(path.read_bytes()).decode('ascii')
        return f'data:{mime};base64,{encoded}'

    def _render_qr(self, card: BingoCard, qr_x: float, qr_y: float, qr_size: float) -> list[str]:
        return render_qr_svg(self.style.portal_base_url, card.serial, qr_x, qr_y, qr_size)

    def _card(self, card: BingoCard, x: float, y: float, width: float, height: float, *, called_numbers: frozenset[int] | None = None) -> str:
        # Express decoration and type in scalable physical points. No grid cell
        # touches the trim, and the footer / header / QR never compete with it.
        unit = min(width / 274.96, height / 128.98)
        pad = 4.0 * unit
        header = 24.0 * unit
        footer = (17.5 if self.style.show_footer else 11.0 if self.style.show_serial else 4.0) * unit
        grid_top, grid_bottom = header + 2.0 * unit, height - footer - 2.0 * unit
        qr_size = 54.0 * unit if self.style.show_qr_zone else 0
        # Frame the QR as a tenth, full-height panel aligned to the number grid.
        # Its white 54pt reservation (including the four-module quiet zone)
        # remains unchanged; use the spare vertical space for a short caption.
        panel_width = qr_size + 2.0 * unit if qr_size else 0
        panel_x = width - pad - panel_width
        qr_x = panel_x + 1.0 * unit
        has_caption = bool(qr_size and self.style.portal_base_url.strip())
        caption_space = 12.0 * unit if has_caption else 0
        qr_y = (grid_top + grid_bottom - qr_size + caption_space) / 2
        grid_right = panel_x - 3.0 * unit if qr_size else width - pad
        gap_x = gap_y = 1.6 * unit
        cell_w = (grid_right - pad - 8 * gap_x) / 9
        cell_h = (grid_bottom - grid_top - 2 * gap_y) / 3
        font = escape(self.style.font_family)
        # Keep even bold two-digit values fully inside the narrowest cell.
        number_size = min(max(7.0, float(self.style.number_font_size)) * unit,
                          cell_w * .75, cell_h * .72)
        serial = escape(card.serial)
        series, card_number = escape(card.serial.split("-")[0]), escape(card.serial.split("-")[-1])
        brand = self.style.brand_title or "FB-BINGO"
        tag = self.style.brand_tagline
        brand_end = width - 82 * unit
        def fitted(value: str, preferred: float, space: float) -> float:
            return min(preferred * unit, space / max(len(value) * .67, 1))
        out = [
            f'<g class="bingo-card" transform="translate({x:.2f},{y:.2f})">',
            f'<rect width="{width:.2f}" height="{height:.2f}" rx="{3*unit:.2f}" fill="{escape(self.style.background_color)}" stroke="{escape(self.style.border_color)}" stroke-width="{.8*unit:.2f}"/>',
            f'<rect x="{pad:.2f}" y="{2*unit:.2f}" width="{width-2*pad:.2f}" height="{header-3*unit:.2f}" rx="{2.8*unit:.2f}" fill="#EEF8FF"/>',
            f'<rect x="{pad:.2f}" y="{header-2*unit:.2f}" width="{width-2*pad:.2f}" height="{1.1*unit:.2f}" fill="{escape(self.style.secondary_accent_color)}"/>',
            f'<circle cx="{14*unit:.2f}" cy="{12*unit:.2f}" r="{8.5*unit:.2f}" fill="{escape(self.style.accent_color)}"/>',
        ]
        if self._logo_href:
            out.append(f'<image href="{self._logo_href}" x="{5*unit:.2f}" y="{3*unit:.2f}" width="{18*unit:.2f}" height="{18*unit:.2f}" preserveAspectRatio="xMidYMid meet"/>')
        else:
            out.append(f'<text x="{14*unit:.2f}" y="{15*unit:.2f}" text-anchor="middle" font-family="Arial,sans-serif" font-size="{8*unit:.2f}" font-weight="900" fill="#FFFFFF">FB</text>')
        out.append(f'<text x="{27*unit:.2f}" y="{12*unit:.2f}" font-family="{font},Arial,sans-serif" font-size="{fitted(brand,10,brand_end-27*unit):.2f}" font-weight="900" fill="#1764B0">{escape(brand)}</text>')
        if self.style.show_tagline:
            out.append(f'<text x="{27*unit:.2f}" y="{19*unit:.2f}" font-family="{font},Arial,sans-serif" font-size="{fitted(tag,5.8,brand_end-27*unit):.2f}" font-weight="bold" fill="#1764B0">{escape(tag)}</text>')
        badge_x = width - 77*unit
        badge_w = 71*unit
        out.append(f'<rect x="{badge_x:.2f}" y="{4*unit:.2f}" width="{badge_w:.2f}" height="{16*unit:.2f}" rx="{3*unit:.2f}" fill="{escape(self.style.accent_color)}"/>')
        out.append(f'<text x="{badge_x+4*unit:.2f}" y="{13.5*unit:.2f}" font-family="{font},Arial,sans-serif" font-size="{5.5*unit:.2f}" font-weight="900" fill="#FFFFFF">CARTÓN</text>')
        out.append(f'<text x="{badge_x+badge_w-3*unit:.2f}" y="{15.8*unit:.2f}" text-anchor="end" font-family="{font},Arial,sans-serif" font-size="{fitted(card_number,12,40*unit):.2f}" font-weight="900" fill="#171B2B">{card_number}</text>')

        for row in range(3):
            for column in range(9):
                cx = pad + column * (cell_w + gap_x)
                cy = grid_top + row * (cell_h + gap_y)
                value = card.grid[row][column]
                fill = self.style.background_color if value is not None else self.style.empty_cell_color if (row+column)%2==0 else "#EEF8FF"
                out.append(f'<rect x="{cx:.2f}" y="{cy:.2f}" width="{cell_w:.2f}" height="{cell_h:.2f}" rx="{1.7*unit:.2f}" fill="{escape(fill)}" stroke="{escape(self.style.border_color)}" stroke-width="{.65*unit:.2f}" class="number-cell"/>')
                if value is not None:
                    # Verification only: keep the original cell, text coordinates,
                    # colours and QR. Add a translucent dauber mark behind the number.
                    if called_numbers is not None and value in called_numbers:
                        radius = min(cell_w, cell_h) * .46
                        out.append(f'<circle class="called-number" data-row="{row}" data-column="{column}" cx="{cx+cell_w/2:.2f}" cy="{cy+cell_h/2:.2f}" r="{radius:.2f}" fill="#F9A8D4" stroke="#B91C70" stroke-width="{.75*unit:.2f}"/>')
                    out.append(f'<text x="{cx+cell_w/2:.2f}" y="{cy+cell_h/2+number_size*.32:.2f}" text-anchor="middle" font-family="{font},Arial,sans-serif" font-size="{number_size:.2f}" font-weight="900" fill="{escape(self.style.number_color)}">{value}</text>')

            if called_numbers is not None and all(value is None or value in called_numbers for value in card.grid[row]):
                ry = grid_top + row * (cell_h + gap_y)
                out.append(f'<rect class="line-row-highlight" x="{pad-.5*unit:.2f}" y="{ry-.5*unit:.2f}" width="{grid_right-pad+unit:.2f}" height="{cell_h+unit:.2f}" rx="{2*unit:.2f}" fill="none" stroke="#16856E" stroke-width="{1.1*unit:.2f}"/>')

        if qr_size:
            out.append(f'<rect class="qr-panel" x="{panel_x:.2f}" y="{grid_top:.2f}" width="{panel_width:.2f}" height="{grid_bottom-grid_top:.2f}" rx="{1.7*unit:.2f}" fill="#FFFFFF" stroke="{escape(self.style.border_color)}" stroke-width="{.65*unit:.2f}"/>')
            if has_caption:
                out.append(f'<text class="qr-caption" x="{panel_x+panel_width/2:.2f}" y="{grid_top+11*unit:.2f}" text-anchor="middle" font-family="{font},Arial,sans-serif" font-size="{6.2*unit:.2f}" font-weight="bold" fill="#1764B0">ESCANEA</text>')
            out.extend(self._render_qr(card, qr_x, qr_y, qr_size))

        if self.style.show_footer:
            out.append(f'<rect x="{pad:.2f}" y="{height-footer:.2f}" width="{width-2*pad:.2f}" height="{footer-pad/2:.2f}" rx="{2*unit:.2f}" fill="#F7FBFF"/>')
            text_y = height-footer+6.3*unit if self.style.show_serial else height-5*unit
            out.append(f'<text x="{pad+2*unit:.2f}" y="{text_y:.2f}" font-family="{font},Arial,sans-serif" font-size="{6.2*unit:.2f}" font-weight="900" fill="#1764B0">SERIE {series}</text>')
            out.append(f'<text x="{width-pad-2*unit:.2f}" y="{text_y:.2f}" text-anchor="end" font-family="{font},Arial,sans-serif" font-size="{fitted(self.style.footer_text,5.5,width-73*unit):.2f}" font-weight="bold" fill="#1764B0">{escape(self.style.footer_text)}</text>')
            if self.style.show_serial:
                out.append(f'<text x="{pad+3*unit:.2f}" y="{height-3.9*unit:.2f}" font-family="{font},Arial,sans-serif" font-size="{5.5*unit:.2f}" fill="{escape(self.style.accent_color)}">★</text>')
        if self.style.show_serial:
            out.append(f'<text x="{width/2:.2f}" y="{height-3.0*unit:.2f}" text-anchor="middle" font-family="{font},Arial,sans-serif" font-size="{7.6*unit:.2f}" font-weight="bold" fill="#1764B0">ID: {serial}</text>')
        out.append('</g>')
        return '\n'.join(out)
