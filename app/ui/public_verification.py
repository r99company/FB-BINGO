"""Projection-only verification; use the actual printed-card renderer."""
from __future__ import annotations

from dataclasses import replace
from html import escape

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QSizePolicy, QVBoxLayout, QWidget

from app.cards import BingoCard
from app.printing import A4PrintLayout, A4SvgRenderer, PrintStyle
from app.printing.qr import load_portal_url


def verification_card_svg(card: BingoCard, called_numbers, style: PrintStyle | None = None) -> str:
    """Exact printed geometry and text, with non-destructive dauber overlays."""
    style = style or PrintStyle(portal_base_url=load_portal_url())
    slot = A4PrintLayout().card_slots()[0]
    try:
        return A4SvgRenderer(style=style).render_card(
            card, width=slot.width, height=slot.height, called_numbers=frozenset(called_numbers)
        )
    except ValueError:
        # A broken portal URL must not stop or falsify card verification.
        return A4SvgRenderer(style=replace(style, portal_base_url="")).render_card(
            card, width=slot.width, height=slot.height, called_numbers=frozenset(called_numbers)
        )


class PublicVerificationView(QWidget):
    """Audience layout: no input controls, sale status, seller, or operator data."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PublicVerification")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("""
            QWidget#PublicVerification { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #07162E,stop:.55 #0B2442,stop:1 #241637); color:#F5F8FF; font-family:'Segoe UI','DejaVu Sans'; }
            QLabel { color:#F2F7FF; background:transparent; }
            QLabel#Brand { color:#8FDEFF; font-weight:900; font-size:28px; }
            QLabel#BrandPink { color:#FF83C5; font-weight:900; font-size:28px; }
            QLabel#Label { color:#9AD8F7; font-weight:700; font-size:16px; }
            QLabel#OnAir { color:#FFD6ED; background:#452040; border:1px solid #B74B90; border-radius:16px; padding:7px 16px; font-weight:800; font-size:14px; }
            QLabel#Hero { font-size:50px; font-weight:900; color:#F4F8FF; padding:10px 16px; border:1px solid #426887; border-radius:18px; background:#132F4B; }
            QLabel#Hero[tone="win"] { color:#FFFFFF; background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #176B70,stop:.55 #19765C,stop:1 #145665); border:2px solid #8AE5CE; }
            QLabel#Hero[tone="line"] { color:#FFFFFF; background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #6B235B,stop:1 #A4347D); border:2px solid #FFACDB; }
            QLabel#Serial { font-size:18px; color:#CFDCF0; font-weight:700; }
            QWidget#PrizePanel { background:#102541; border:1px solid #5484A5; border-radius:20px; }
            QLabel#Prize { font-size:25px; font-weight:800; color:#FFFFFF; }
            QLabel#PrizeTitle { color:#FFB7E1; font-size:18px; font-weight:900; }
            QLabel#Summary { font-size:23px; font-weight:900; color:#FFFFFF; }
            QLabel#Hint { color:#9BC4DE; font-size:13px; font-weight:600; }
            QLabel#Ball { min-width:55px; max-width:55px; min-height:55px; max-height:55px; border-radius:27px; background:qradialgradient(cx:.34,cy:.25,radius:.85,stop:0 #5CC6EC,stop:.45 #236AA2,stop:1 #12375F); border:2px solid #A8E8FF; color:#FFFFFF; font-weight:900; font-size:25px; }
            QLabel#Ball[current="true"] { background:qradialgradient(cx:.34,cy:.25,radius:.85,stop:0 #FFB3DD,stop:.45 #ED5DB4,stop:1 #971C70); color:#FFFFFF; border:3px solid #FFF0FA; }
            QProgressBar { border:0; border-radius:5px; background:#27455B; min-height:10px; max-height:10px; }
            QProgressBar::chunk { background:#57DBC1; border-radius:5px; }
            QSvgWidget { background:transparent; }
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 20, 28, 20)
        root.setSpacing(12)
        top = QHBoxLayout()
        brand = QLabel("FB"); brand.setObjectName("Brand"); top.addWidget(brand)
        brand2 = QLabel("BINGO"); brand2.setObjectName("BrandPink"); top.addWidget(brand2)
        top.addStretch()
        caption = QLabel("●  VERIFICACIÓN EN DIRECTO"); caption.setObjectName("OnAir")
        top.addWidget(caption)
        root.addLayout(top)
        self.hero = QLabel("VERIFICACIÓN"); self.hero.setObjectName("Hero")
        self.hero.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.hero)
        self.serial = QLabel(""); self.serial.setObjectName("Serial")
        self.serial.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.serial)
        middle = QHBoxLayout(); middle.setSpacing(18)
        self.card = QSvgWidget(); self.card.setMinimumSize(440, 200)
        self.card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.card.setProperty("svg_content", "")
        middle.addWidget(self.card, 1)
        panel = QWidget(); panel.setObjectName("PrizePanel"); panel.setFixedWidth(330)
        p = QVBoxLayout(panel); p.setContentsMargins(20, 20, 20, 18); p.setSpacing(12)
        title = QLabel("PREMIOS DEL CARTÓN"); title.setObjectName("PrizeTitle"); title.setWordWrap(True)
        p.addWidget(title)
        self.prize = QLabel(""); self.prize.setObjectName("Prize"); self.prize.setWordWrap(True); self.prize.setTextFormat(Qt.TextFormat.RichText)
        p.addWidget(self.prize)
        p.addStretch()
        caveat = QLabel("Importes por modalidad · pago por confirmar."); caveat.setWordWrap(True)
        caveat.setObjectName("Hint"); p.addWidget(caveat)
        middle.addWidget(panel)
        root.addLayout(middle, 1)
        bottom = QHBoxLayout(); bottom.setSpacing(10)
        progress = QVBoxLayout(); progress.setSpacing(6)
        self.summary = QLabel(""); self.summary.setObjectName("Summary"); progress.addWidget(self.summary)
        self.progress = QProgressBar(); self.progress.setRange(0, 15); self.progress.setTextVisible(False)
        progress.addWidget(self.progress)
        bottom.addLayout(progress, 1); bottom.addStretch()
        recent = QLabel("ÚLTIMAS BOLAS"); recent.setObjectName("Label"); bottom.addWidget(recent)
        self.balls = []
        for n in range(5):
            ball = QLabel("—"); ball.setObjectName("Ball"); ball.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ball.setProperty("current", n == 0); self.balls.append(ball); bottom.addWidget(ball)
        root.addLayout(bottom)
        legend = QLabel("●  Rosa: número cantado     ▢  Marco verde: línea completa")
        legend.setObjectName("Hint"); root.addWidget(legend)

    def present(self, card: BingoCard, history, bingo: bool, rows: tuple[int, ...], payment: str) -> None:
        self.hero.setText("¡BINGO!" if bingo else "¡DOBLE LÍNEA!" if len(rows) > 1 else "¡LÍNEA!" if rows else "AÚN SIN PREMIO")
        self.hero.setProperty("tone", "win" if bingo else "line" if rows else "neutral")
        self.hero.style().unpolish(self.hero); self.hero.style().polish(self.hero)
        self.serial.setText(f"CARTÓN {card.serial}  ·  90 BOLAS")
        svg = verification_card_svg(card, history)
        self.card.load(QByteArray(svg.encode("utf-8"))); self.card.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        self.card.setProperty("svg_content", svg)
        called = set(history); hits = len(card.numbers & called)
        self.summary.setText(f"{hits} / 15 aciertos   ·   {len(called)} / 90 bolas")
        self.progress.setValue(hits)
        recent = tuple(history)[-5:][::-1]
        for idx, ball in enumerate(self.balls):
            ball.setText(str(recent[idx]) if idx < len(recent) else "—")
        # Do not change configured amounts or award logic.
        lines = payment.splitlines()
        if len(lines) > 1:
            heading = lines[0]
            values = [line for line in lines[1:] if line.strip()]
            if "confirmar orden" in heading:
                values.append("Orden del bingo por confirmar")
            blocks = []
            for line in values:
                name, separator, detail = line.partition(": ")
                if separator:
                    blocks.append('<p style="margin:4px 0 12px;"><span style="font-size:14px;color:#9AD8F7;">'
                                  + escape(name) + '</span><br/><span style="font-size:25px;color:#FFFFFF;">'
                                  + escape(detail) + '</span></p>')
                else:
                    blocks.append('<p style="font-size:13px;color:#FFB7E1;">' + escape(line) + '</p>')
            self.prize.setText("".join(blocks))
        else:
            self.prize.setText('<p style="font-size:23px;color:#FFFFFF;">' + escape(payment) + '</p>')

    def clear(self) -> None:
        self.hero.setText("VERIFICACIÓN")
        self.hero.setProperty("tone", "neutral")
        self.hero.style().unpolish(self.hero); self.hero.style().polish(self.hero)
        self.serial.clear(); self.prize.clear(); self.summary.clear(); self.progress.reset()
        self.card.load(QByteArray()); self.card.setProperty("svg_content", "")
        for ball in self.balls:
            ball.setText("—")
