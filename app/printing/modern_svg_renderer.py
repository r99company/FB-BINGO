from __future__ import annotations

import base64
from html import escape
from functools import cached_property
from pathlib import Path
from typing import Sequence

from app.cards import BingoCard
from app.printing.layout import A4PrintLayout, PrintStyle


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

    def render_card(self, card: BingoCard, *, width: float = 180.0, height: float = 82.0) -> str:
        parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width:.2f}mm" height="{height:.2f}mm" viewBox="0 0 {width:.2f} {height:.2f}">',
            f'<rect width="100%" height="100%" fill="{escape(self.style.background_color)}"/>',
            self._card(card, 0, 0, width, height),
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

    def _card(self, card: BingoCard, x: float, y: float, width: float, height: float) -> str:
        header = min(21.0, height * 0.20)
        footer = min(12.0, height * 0.12) if self.style.show_footer else 2.0
        grid_top = header + 1.5
        grid_bottom = height - footer - 1.5
        gap_x = min(1.45, max(1.0, width / 78.0))
        gap_y = min(1.65, max(1.15, height / 48.0))
        cell_w = (width - gap_x * 8) / 9
        cell_h = (grid_bottom - grid_top - gap_y * 2) / 3
        logo = self._logo_href
        serial = escape(card.serial)
        series = escape(card.serial.split('-')[0])
        card_number = escape(card.serial.split('-')[-1])
        badge_w = min(29.0, width * 0.22)
        font = escape(self.style.font_family)
        number_size = max(7.0, min(12.0, float(self.style.number_font_size)))
        qr_size = min(12.0, max(9.0, header - 6.0)) if self.style.show_qr_zone else 0.0
        qr_x = width - qr_size - 4.0 if qr_size else width
        # La placa CARTÓN queda a la izquierda de la zona QR. Nunca comparte
        # su rectángulo con el QR ni con el número identificador.
        badge_x = max(4.0, qr_x - badge_w - 3.0) if qr_size else width - badge_w - 5.0
        out = [
            f'<g class="bingo-card" transform="translate({x:.2f},{y:.2f})">',
            f'<rect width="{width:.2f}" height="{height:.2f}" rx="5" fill="{escape(self.style.background_color)}" stroke="{escape(self.style.border_color)}" stroke-width="1.2"/>',
            f'<path d="M0 5 Q{width*.28:.2f} {header*.92:.2f} {width*.58:.2f} {header*.42:.2f} T{width:.2f} 4 L{width:.2f} 0 L0 0 Z" fill="{escape(self.style.accent_color)}" opacity="0.88"/>',
            f'<path d="M0 {header*.76:.2f} Q{width*.30:.2f} {header*1.04:.2f} {width*.62:.2f} {header*.66:.2f} T{width:.2f} {header*.72:.2f}" fill="none" stroke="{escape(self.style.secondary_accent_color)}" stroke-width="3" opacity="0.95"/>',
        ]
        if logo:
            out.append('<circle cx="14" cy="12" r="10" fill="#FFFFFF" opacity="0.96"/>')
            out.append(f'<image href="{logo}" x="5" y="3" width="18" height="18" preserveAspectRatio="xMidYMid meet"/>')
        else:
            out.append('<circle cx="14" cy="12" r="10" fill="#FFFFFF" opacity="0.96"/>')
            out.append('<text x="14" y="14.4" text-anchor="middle" font-family="Arial,sans-serif" font-size="6.4" font-weight="900" fill="#1A67B7">FB</text>')
            out.append('<text x="14" y="19" text-anchor="middle" font-family="Arial,sans-serif" font-size="3.2" font-weight="900" fill="#FF4FA3">BINGO</text>')
        out.append(f'<text x="31" y="10.5" font-family="{font},Arial,sans-serif" font-size="6.2" font-weight="900" fill="#1764B0">{escape(self.style.brand_title or "FB-BINGO")}</text>')
        if self.style.show_tagline:
            out.append(f'<text x="31" y="17" font-family="{font},Arial,sans-serif" font-size="4.2" font-weight="bold" fill="#1764B0">{escape(self.style.brand_tagline)}</text>')

        if qr_size:
            out.append(f'<rect class="qr-zone" x="{qr_x:.2f}" y="3.0" width="{qr_size:.2f}" height="{qr_size:.2f}" rx="1.2" fill="#FFFFFF" stroke="{escape(self.style.accent_color)}" stroke-width="0.8"/>')
            out.append(f'<path d="M{qr_x+1.6:.2f} 4.6h3.2v3.2h-3.2z M{qr_x+qr_size-4.8:.2f} 4.6h3.2v3.2h-3.2z M{qr_x+1.6:.2f} {qr_size-1.8:.2f}h3.2v3.2h-3.2z M{qr_x+5.6:.2f} 9h2v2h-2z M{qr_x+8.5:.2f} 7.8h1.8v1.8h-1.8z M{qr_x+5.4:.2f} 12h1.8v1.8h-1.8z" fill="#111827"/>')
            out.append(f'<text x="{qr_x+qr_size/2:.2f}" y="{qr_size+7.0:.2f}" text-anchor="middle" font-family="{font},Arial,sans-serif" font-size="2.7" font-weight="bold" fill="{escape(self.style.accent_color)}">QR</text>')

        out.append(f'<rect x="{badge_x:.2f}" y="{header-8:.2f}" width="{badge_w:.2f}" height="7" rx="2.5" fill="{escape(self.style.accent_color)}"/>')
        out.append(f'<text x="{badge_x+badge_w/2:.2f}" y="{header-3.2:.2f}" text-anchor="middle" font-family="{font},Arial,sans-serif" font-size="4.0" font-weight="900" fill="#FFFFFF">CARTÓN</text>')
        out.append(f'<text x="{badge_x+badge_w/2:.2f}" y="{header-0.8:.2f}" text-anchor="middle" font-family="{font},Arial,sans-serif" font-size="9.8" font-weight="900" fill="{escape(self.style.number_color)}">{card_number}</text>')

        for row in range(3):
            for column in range(9):
                cx = column * (cell_w + gap_x)
                cy = grid_top + row * (cell_h + gap_y)
                value = card.grid[row][column]
                if value is not None:
                    fill = self.style.background_color
                elif (row + column) % 2 == 0:
                    fill = self.style.empty_cell_color
                else:
                    fill = "#EEF8FF"
                out.append(f'<rect x="{cx:.2f}" y="{cy:.2f}" width="{cell_w:.2f}" height="{cell_h:.2f}" rx="2.2" fill="{escape(fill)}" stroke="{escape(self.style.accent_color)}" stroke-width="0.55"/>')
                if value is not None:
                    out.append(f'<text x="{cx+cell_w/2:.2f}" y="{cy+cell_h*.68:.2f}" text-anchor="middle" font-family="{font},Arial,sans-serif" font-size="{number_size:.1f}" font-weight="900" fill="{escape(self.style.number_color)}">{value}</text>')
                elif (row + column) % 3 == 1:
                    out.append(f'<text x="{cx+cell_w/2:.2f}" y="{cy+cell_h*.68:.2f}" text-anchor="middle" font-family="{font},Arial,sans-serif" font-size="{number_size:.1f}" fill="{escape(self.style.accent_color)}">★</text>')

        if self.style.show_footer:
            out.append(f'<rect x="3" y="{height-footer:.2f}" width="{width-6:.2f}" height="{max(1,footer-1):.2f}" rx="3" fill="#F7FBFF" opacity="0.98"/>')
            out.append(f'<text x="8" y="{height-3:.2f}" font-family="{font},Arial,sans-serif" font-size="4.1" font-weight="900" fill="#1764B0">SERIE {series}</text>')
            out.append(f'<text x="{width/2:.2f}" y="{height-3:.2f}" text-anchor="middle" font-family="{font},Arial,sans-serif" font-size="3.8" font-weight="bold" fill="#1764B0">{escape(self.style.footer_text)}</text>')
        if self.style.show_serial:
            out.append(f'<text x="{width-5:.2f}" y="{height-3:.2f}" text-anchor="end" font-family="{font},Arial,sans-serif" font-size="3.2" fill="#1764B0">ID: {serial}</text>')
        out.append('</g>')
        return '\n'.join(out)
