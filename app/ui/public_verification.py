"""Projection-only verification presentation. Never used to print or award prizes."""
from __future__ import annotations

from html import escape

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.cards import BingoCard


def verification_card_svg(card: BingoCard, called_numbers) -> str:
    """Preserve every exact saved cell, including blanks, with circular balls."""
    called = set(called_numbers)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 290">',
             '<g class="bingo-card"><rect x="3" y="3" width="594" height="284" rx="15" fill="#EDF3F8"/>',
             '<path d="M18 3H582Q597 3 597 18V60H3V18Q3 3 18 3" fill="#233B54"/>',
             '<text x="20" y="26" fill="#D6E9FA" font-family="sans-serif" font-weight="bold" font-size="17">FB-BINGO</text>',
             '<text x="20" y="45" fill="#B6C8D8" font-family="sans-serif" font-size="11">MATRIZ ORIGINAL · 90 BOLAS</text>',
             '<text x="580" y="22" fill="#B8CFE3" font-family="sans-serif" font-size="11" text-anchor="end">CARTÓN</text>',
             f'<text x="580" y="44" fill="#FFFFFF" font-family="sans-serif" font-weight="bold" font-size="21" text-anchor="end">{escape(card.serial)}</text>']
    for row, values in enumerate(card.grid):
        y = 75 + row * 66
        for column, value in enumerate(values):
            x = 15 + column * 64
            parts.append(f'<rect x="{x}" y="{y}" width="58" height="58" rx="8" fill="#DBE5ED"/>')
            if value is None:
                continue
            matched = value in called
            fill = "#E9AACE" if matched else "#FFFFFF"
            ring = "#A94E89" if matched else "#97B4CB"
            cls = ' class="called-number"' if matched else ' class="uncalled-number"'
            parts.append(f'<circle{cls} cx="{x+29}" cy="{y+29}" r="24" fill="{fill}" stroke="{ring}" stroke-width="2.5"/>')
            if matched:
                parts.append(f'<circle cx="{x+29}" cy="{y+29}" r="20.2" fill="none" stroke="#FFF6FD" stroke-width="1.5"/>')
            parts.append(f'<text x="{x+29}" y="{y+36.5}" font-family="sans-serif" font-weight="bold" font-size="24" text-anchor="middle" fill="#19263A">{value}</text>')
        if any(v is not None for v in values) and all(v is None or v in called for v in values):
            parts.append(f'<rect class="line-row-highlight" x="11" y="{y-4}" width="578" height="66" rx="12" fill="none" stroke="#248477" stroke-width="3"/>')
    parts.append('</g></svg>')
    return "".join(parts)


class PublicVerificationView(QWidget):
    """Audience layout: no input controls, sale status, seller, or operator data."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PublicVerification")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("""
            QWidget#PublicVerification { background:#0B1528; color:#F5F8FF; font-family:'Segoe UI','DejaVu Sans'; }
            QLabel { color:#E8F0FC; background:transparent; }
            QLabel#Brand { color:#D8E9FF; font-weight:800; font-size:25px; }
            QLabel#Label { color:#8CB6D4; font-weight:700; font-size:16px; }
            QLabel#Hero { font-size:45px; font-weight:900; color:#E6EFFB; padding:9px; }
            QLabel#Hero[tone="win"] { color:#BBF2D9; }
            QLabel#Hero[tone="line"] { color:#F0B6DC; }
            QLabel#Serial { font-size:19px; color:#BDD0E8; font-weight:700; }
            QWidget#PrizePanel { background:#192A41; border:1px solid #334B65; border-radius:18px; }
            QLabel#Prize { font-size:22px; font-weight:700; color:#F3D7EB; }
            QLabel#Summary { font-size:20px; font-weight:700; color:#D3E4F7; }
            QLabel#Ball { min-width:46px; max-width:46px; min-height:46px; max-height:46px; border-radius:23px; background:#203B55; border:2px solid #9BCBE7; color:#FFFFFF; font-weight:800; font-size:22px; }
            QLabel#Ball[current="true"] { background:#E4ABCF; color:#18253A; border:2px solid #FFE5F4; }
            QSvgWidget { background:transparent; }
        """)
        root = QVBoxLayout(self); root.setContentsMargins(32, 20, 32, 20); root.setSpacing(10)
        top = QHBoxLayout()
        brand = QLabel("FB·BINGO"); brand.setObjectName("Brand"); top.addWidget(brand)
        top.addStretch()
        caption = QLabel("VERIFICACIÓN EN DIRECTO"); caption.setObjectName("Label"); top.addWidget(caption)
        root.addLayout(top)
        self.hero = QLabel("VERIFICACIÓN"); self.hero.setObjectName("Hero"); self.hero.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.serial = QLabel(""); self.serial.setObjectName("Serial"); self.serial.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.hero); root.addWidget(self.serial)
        middle = QHBoxLayout(); middle.setSpacing(22)
        self.card = QSvgWidget(); self.card.setMinimumSize(450, 230); self.card.setProperty("svg_content", "")
        middle.addWidget(self.card, 1)
        panel = QWidget(); panel.setObjectName("PrizePanel"); panel.setFixedWidth(340)
        p = QVBoxLayout(panel); p.setContentsMargins(20, 20, 20, 20); p.setSpacing(12)
        title = QLabel("PREMIOS CONFIGURADOS"); title.setObjectName("Label"); title.setWordWrap(True); p.addWidget(title)
        self.prize = QLabel(""); self.prize.setObjectName("Prize"); self.prize.setWordWrap(True); p.addWidget(self.prize)
        p.addStretch()
        caveat = QLabel("Importes por modalidad. No constituyen pago confirmado."); caveat.setWordWrap(True); caveat.setObjectName("Label"); p.addWidget(caveat)
        middle.addWidget(panel); root.addLayout(middle, 1)
        bottom = QHBoxLayout(); bottom.setSpacing(9)
        self.summary = QLabel(""); self.summary.setObjectName("Summary"); bottom.addWidget(self.summary); bottom.addStretch()
        recent = QLabel("ÚLTIMAS BOLAS"); recent.setObjectName("Label"); bottom.addWidget(recent)
        self.balls = []
        for n in range(5):
            ball = QLabel("—"); ball.setObjectName("Ball"); ball.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ball.setProperty("current", n == 0); self.balls.append(ball); bottom.addWidget(ball)
        root.addLayout(bottom)
        legend = QLabel("Rosa con doble aro: número cantado   ·   Marco verde: línea completa")
        legend.setObjectName("Label"); root.addWidget(legend)

    def present(self, card: BingoCard, history, bingo: bool, rows: tuple[int, ...], payment: str) -> None:
        self.hero.setText("¡BINGO!" if bingo else "¡DOBLE LÍNEA!" if len(rows) > 1 else "¡LÍNEA!" if rows else "AÚN SIN PREMIO")
        self.hero.setProperty("tone", "win" if bingo else "line" if rows else "neutral")
        self.hero.style().unpolish(self.hero); self.hero.style().polish(self.hero)
        self.serial.setText(f"CARTÓN {card.serial}  ·  MODELO {card.model.value}")
        svg = verification_card_svg(card, history)
        self.card.load(QByteArray(svg.encode("utf-8"))); self.card.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio); self.card.setProperty("svg_content", svg)
        called = set(history)
        self.summary.setText(f"{len(card.numbers & called)} / 15 aciertos   ·   {len(called)} / 90 bolas")
        recent = tuple(history)[-5:][::-1]
        for idx, ball in enumerate(self.balls):
            ball.setText(str(recent[idx]) if idx < len(recent) else "—")
        # Keep precise configured amounts and optional order caveat, but omit
        # operator-specific headings already conveyed by the audience panel.
        lines = payment.splitlines()
        if len(lines) > 1:
            heading = lines[0]
            values = [line for line in lines[1:] if line.strip()]
            if "confirmar orden" in heading:
                values.append("Orden del bingo por confirmar")
            self.prize.setText("\n\n".join(values))
        else:
            self.prize.setText(payment)

    def clear(self) -> None:
        self.hero.setText("VERIFICACIÓN")
        self.serial.clear(); self.prize.clear(); self.summary.clear()
        self.card.load(QByteArray()); self.card.setProperty("svg_content", "")
        for ball in self.balls:
            ball.setText("—")
