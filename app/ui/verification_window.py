from __future__ import annotations

from decimal import Decimal, InvalidOperation

from app.cards import BingoCard, CardModel
from app.ui.public_verification import verification_card_svg
from app.verification import CardCheckService, VerificationRecord, VerificationService

try:
    from PySide6.QtCore import QByteArray, Qt, QTimer
    from PySide6.QtSvgWidgets import QSvgWidget
    from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QVBoxLayout, QWidget
except ImportError:  # pragma: no cover
    class QWidget:  # type: ignore[no-redef]
        pass


class VerificationWindow(QWidget):
    """Verificación operativa por número, mostrando el cartón exacto y las bolas jugadas."""

    def __init__(self, card_lookup=None, called_numbers=None, verification_service: VerificationService | None = None, expected_model: CardModel | str | None = None, called_numbers_provider=None, expected_model_provider=None, prizes_provider=None, public_window_provider=None):
        super().__init__()
        self.setWindowTitle("FB-BINGO — Verificación de cartón")
        self.resize(1280, 720)
        self.setMinimumSize(1060, 640)
        self.card_lookup = card_lookup
        self.called_numbers = called_numbers if called_numbers is not None else set()
        self.called_numbers_provider = called_numbers_provider
        self.expected_model_provider = expected_model_provider
        self.prizes_provider = prizes_provider
        self.public_window_provider = public_window_provider
        self._public_window = None
        self._public_payload = None
        self._prizes = {}
        self.verification_service = verification_service
        self.expected_model = expected_model
        self.result: VerificationRecord | None = None
        self._verified_snapshot = None
        self._live_snapshot = None
        self.card_preview = QSvgWidget()
        self.card_preview.setMinimumHeight(210)
        self.card_preview.setProperty("svg_content", "")
        self.setStyleSheet("""
            QWidget { background:#0B1322; color:#EAF1FA; font-family:'Segoe UI', 'DejaVu Sans'; font-size:13px; }
            QWidget#Panel { background:#121F32; border:1px solid #25364C; border-radius:16px; }
            QWidget#MainPanel { background:#101C2D; border:1px solid #27384F; border-radius:16px; }
            QLabel { background:transparent; }
            QLabel#Brand { font-size:24px; font-weight:800; color:#D5EAFF; letter-spacing:1px; }
            QLabel#Kicker { font-size:11px; font-weight:700; color:#83B8D7; }
            QLabel#Title { font-size:25px; font-weight:700; color:#F8FAFC; }
            QLabel#Model { font-size:14px; font-weight:700; color:#B6DCEE; }
            QLabel#Hint { color:#A7B7C9; font-size:12px; }
            QLabel#Section { color:#C3D5E8; font-size:14px; font-weight:700; }
            QLabel#Label { color:#94AAC2; font-size:12px; font-weight:600; }
            QLabel#StatusKicker { color:#93AEC7; font-size:11px; font-weight:700; }
            QLineEdit { background:#0B1424; border:1px solid #38516D; border-radius:10px; color:#F8FAFC; padding:10px; font-size:24px; font-weight:700; selection-background-color:#CB80A8; selection-color:#101A2A; }
            QLineEdit:focus { border:2px solid #E3A3CA; padding:9px; }
            QPushButton { min-height:48px; background:#1B2D43; border:1px solid #344A61; border-radius:10px; color:#F4F8FE; font-size:21px; font-weight:700; }
            QPushButton:hover { background:#29425F; border-color:#9ED1EF; }
            QPushButton:pressed { background:#304B68; }
            QPushButton#Verify { background:#E3B3D1; color:#172239; border:1px solid #F3CDE7; font-size:17px; font-weight:800; min-height:48px; }
            QPushButton#Verify:hover { background:#F0C7E1; }
            QPushButton#Clear { background:transparent; border:1px solid #3C5068; min-height:35px; font-size:13px; color:#D8E5F4; }
            QPushButton#Clear:disabled { color:#667B91; border-color:#28394D; }
            QLabel#Result { font-size:20px; font-weight:800; color:#D8E6F6; background:#1B3045; border-radius:12px; padding:16px; }
            QLabel#Result[tone="win"] { background:#153A37; color:#CFF7E5; border-left:5px solid #5FC4A2; }
            QLabel#Result[tone="line"] { background:#3C2942; color:#F5D6E9; border-left:5px solid #E3A3CA; }
            QLabel#Result[tone="error"] { background:#3A2C34; color:#FFD0BE; border-left:5px solid #DB9F85; }
            QLabel#Payment { font-size:15px; font-weight:700; color:#DBE3EA; background:#182A3F; border-radius:10px; padding:12px; }
            QLabel#PrizeDetail { font-size:13px; font-weight:600; color:#C5D4E6; }
            QLabel#ActivePrizes { font-size:14px; color:#E2EDF7; background:#182A3D; border-radius:10px; padding:12px; }
            QSvgWidget { background:transparent; border:0; }
            QProgressBar { background:#1C2B40; border:0; border-radius:8px; text-align:center; font-weight:700; min-height:24px; color:#EEF7FF; }
            QProgressBar::chunk { background:#3B8294; border-radius:8px; }
            QLabel#Live { background:#172C41; color:#C4E9F7; border-radius:9px; padding:10px; font-size:13px; font-weight:700; }
        """)
        self.serial_input = QLineEdit()
        self.serial_input.setPlaceholderText("Ej. 11534")
        self.serial_input.setAccessibleName("Número o serial del cartón")
        self.serial_input.setMaxLength(32)
        self.serial_input.returnPressed.connect(self.verify)
        self.serial_input.textChanged.connect(self._invalidate_input)
        self.model_label = QLabel(self._model_text()); self.model_label.setObjectName("Model")
        self.result_label = QLabel("INGRESE EL NÚMERO DEL CARTÓN"); self.result_label.setObjectName("Result"); self.result_label.setAlignment(Qt.AlignmentFlag.AlignCenter); self.result_label.setWordWrap(True)
        self.detail_label = QLabel(""); self.detail_label.setObjectName("Hint"); self.detail_label.setWordWrap(True); self.detail_label.setTextFormat(Qt.TextFormat.PlainText)
        self.prize_detail_label = QLabel(""); self.prize_detail_label.setObjectName("PrizeDetail"); self.prize_detail_label.setAlignment(Qt.AlignmentFlag.AlignCenter); self.prize_detail_label.setWordWrap(True); self.prize_detail_label.setTextFormat(Qt.TextFormat.PlainText)
        self.payment_label = QLabel("Premio: —"); self.payment_label.setObjectName("Payment"); self.payment_label.setAlignment(Qt.AlignmentFlag.AlignCenter); self.payment_label.setWordWrap(True)
        self.active_prizes_label = QLabel(); self.active_prizes_label.setObjectName("ActivePrizes"); self.active_prizes_label.setWordWrap(True)
        self.live_label = QLabel(); self.live_label.setObjectName("Live"); self.live_label.setWordWrap(True)
        self.calls_label = QLabel(); self.calls_label.setObjectName("Hint"); self.calls_label.setWordWrap(True)
        self.hits = QProgressBar(); self.hits.setRange(0, 15); self.hits.setFormat("—   Aciertos del cartón")
        self.missing_label = QLabel("Los números faltantes aparecerán aquí."); self.missing_label.setObjectName("Hint"); self.missing_label.setWordWrap(True)
        button = QPushButton("VERIFICAR · ENTER"); button.setObjectName("Verify"); button.clicked.connect(self.verify)
        layout = QVBoxLayout(self); layout.setContentsMargins(22, 16, 22, 18); layout.setSpacing(14)
        header = QHBoxLayout(); header.setSpacing(22)
        brand = QLabel("FB·BINGO"); brand.setObjectName("Brand"); header.addWidget(brand)
        heading = QVBoxLayout(); heading.setSpacing(1)
        category = QLabel("CONSOLA OPERATIVA"); category.setObjectName("Kicker"); heading.addWidget(category)
        title = QLabel("Verificación de cartones"); title.setObjectName("Title"); heading.addWidget(title)
        header.addLayout(heading); header.addStretch(1); header.addWidget(self.model_label)
        layout.addLayout(header)
        body = QHBoxLayout(); body.setSpacing(15); layout.addLayout(body, 1)
        left_panel = QWidget(); left_panel.setObjectName("Panel"); left_panel.setFixedWidth(264)
        left = QVBoxLayout(left_panel); left.setContentsMargins(16, 18, 16, 16); left.setSpacing(10)
        label = QLabel("Buscar cartón"); label.setObjectName("Section"); left.addWidget(label)
        caption = QLabel("Número o serial impreso"); caption.setObjectName("Label"); left.addWidget(caption)
        left.addWidget(self.serial_input)
        keypad = QGridLayout(); keypad.setSpacing(7)
        for index, digit in enumerate("789456123"):
            key = QPushButton(digit); key.setObjectName("Key"+digit); key.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            key.clicked.connect(lambda checked=False, value=digit: self._key(value)); keypad.addWidget(key, index//3, index%3)
        for index, value in enumerate(("-", "0", "⌫")):
            key = QPushButton(value); key.setObjectName("KeyBackspace" if value == "⌫" else "Key"+value); key.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            key.clicked.connect(lambda checked=False, digit=value: self._key(digit)); keypad.addWidget(key, 3, index)
        left.addLayout(keypad); left.addWidget(button)
        clear = QPushButton("Limpiar / nuevo cartón"); clear.setObjectName("Clear"); clear.clicked.connect(self.serial_input.clear); left.addWidget(clear)
        self.public_button = QPushButton("Mostrar en pantalla pública"); self.public_button.setObjectName("Clear"); self.public_button.setEnabled(False); self.public_button.clicked.connect(self._show_public); left.addWidget(self.public_button)
        left.addSpacing(6); live_title = QLabel("Partida en directo"); live_title.setObjectName("Section"); left.addWidget(live_title)
        left.addWidget(self.live_label)
        # The full 90-ball history is available without expanding the console.
        from PySide6.QtWidgets import QScrollArea
        history_scroll = QScrollArea(); history_scroll.setWidgetResizable(True); history_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        history_scroll.setStyleSheet("QScrollArea {background:transparent;border:0;} QScrollArea > QWidget > QWidget {background:transparent;}")
        history_scroll.setWidget(self.calls_label); history_scroll.setMinimumHeight(45); left.addWidget(history_scroll, 1)
        body.addWidget(left_panel)
        main_panel = QWidget(); main_panel.setObjectName("MainPanel")
        center = QVBoxLayout(main_panel); center.setContentsMargins(18, 18, 18, 16); center.setSpacing(11)
        section = QLabel("RESULTADO DE LA CONSULTA"); section.setObjectName("StatusKicker")
        center.addWidget(section); center.addWidget(self.result_label); center.addWidget(self.prize_detail_label)
        card_title = QLabel("Matriz original del cartón"); card_title.setObjectName("Section"); center.addWidget(card_title)
        center.addWidget(self.card_preview, 1)
        legend = QLabel("● Rosa  ·  Número cantado     ▭ Verde  ·  Línea completa"); legend.setObjectName("Hint"); center.addWidget(legend)
        center.addWidget(self.hits); center.addWidget(self.missing_label); center.addWidget(self.detail_label)
        body.addWidget(main_panel, 1)
        prize_panel = QWidget(); prize_panel.setObjectName("Panel"); prize_panel.setFixedWidth(278)
        right = QVBoxLayout(prize_panel); right.setContentsMargins(16, 18, 16, 16); right.setSpacing(12)
        title2 = QLabel("Premios de partida"); title2.setObjectName("Section"); right.addWidget(title2)
        desc = QLabel("Importes activos configurados por el operador."); desc.setObjectName("Hint"); desc.setWordWrap(True); right.addWidget(desc)
        right.addWidget(self.active_prizes_label)
        title3 = QLabel("Modalidades alcanzadas"); title3.setObjectName("Section"); right.addWidget(title3)
        right.addWidget(self.payment_label)
        notice = QLabel("La verificación no registra un pago. Los premios no se acumulan automáticamente."); notice.setObjectName("Hint"); notice.setWordWrap(True); right.addWidget(notice)
        right.addStretch(1); body.addWidget(prize_panel)
        self._clear_card()
        self._update_live(self.called_numbers)
        self._refresh_timer = QTimer(self); self._refresh_timer.setInterval(300); self._refresh_timer.timeout.connect(self._refresh_live)
        self._refresh_timer.start()
        self.serial_input.setFocus()

    def _key(self, digit: str) -> None:
        if digit == "⌫":
            self.serial_input.backspace()
        else:
            self.serial_input.insert(digit)
        self.serial_input.setFocus()

    def _set_status(self, text: str, tone: str = "neutral") -> None:
        self.result_label.setText(text)
        self.result_label.setProperty("tone", tone)
        self.result_label.style().unpolish(self.result_label)
        self.result_label.style().polish(self.result_label)
        self.result_label.update()

    def _invalidate(self, text: str, tone: str = "neutral") -> None:
        self.result = None
        self._verified_snapshot = None
        self._public_payload = None
        if hasattr(self, "public_button"):
            self.public_button.setEnabled(False)
        if self._public_window is not None:
            self._public_window.clear_public_verification()
        self._clear_card()
        self._set_status(text, tone)
        self.prize_detail_label.clear(); self.detail_label.clear(); self.payment_label.setText("Premio: —")
        self.hits.reset(); self.hits.setFormat("—   Aciertos del cartón")
        self.missing_label.setText("Los números faltantes aparecerán aquí.")

    def _invalidate_input(self, _text: str) -> None:
        self._invalidate("CARTÓN PENDIENTE DE VERIFICACIÓN")

    def _update_live(self, numbers) -> None:
        ordered = tuple(numbers)
        if ordered == self._live_snapshot:
            return
        self._live_snapshot = ordered
        called = set(ordered)
        last = f"   ·   Última: {ordered[-1]}" if ordered and isinstance(numbers, (list, tuple)) else ""
        self.live_label.setText(f"Bolas cantadas: {len(called)} / 90{last}")
        self.calls_label.setText(" · ".join(map(str, sorted(called))) or "Aún no hay bolas cantadas.")

    def _snapshot(self):
        numbers = self.called_numbers_provider() if self.called_numbers_provider is not None else self.called_numbers
        if self.expected_model_provider is not None:
            self.set_expected_model(self.expected_model_provider())
        self.called_numbers = numbers
        self._update_live(numbers)
        self._prizes = dict(self.prizes_provider() or {}) if self.prizes_provider is not None else {}
        self._update_active_prizes()
        keys = ("line", "double_line", "bingo", "second_bingo")
        prize_config = tuple((key, self._prizes.get(key), self._prizes.get(key + "_amount")) for key in keys)
        return frozenset(numbers), self.expected_model, prize_config

    def _refresh_live(self) -> None:
        if not self.isVisible():
            return
        try:
            snapshot = self._snapshot()
        except Exception:
            self._invalidate("NO SE PUDO ACTUALIZAR LA PARTIDA", "error")
            self._live_snapshot = None
            self.live_label.setText("Bolas cantadas: no disponibles")
            self.calls_label.clear()
            return
        if self._verified_snapshot is not None and snapshot != self._verified_snapshot:
            self._invalidate("PARTIDA ACTUALIZADA · VUELVA A VERIFICAR")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._refresh_live()

    def set_expected_model(self, model: CardModel | str | None) -> None:
        if model != self.expected_model:
            self._invalidate("MODELO ACTUALIZADO · VUELVA A VERIFICAR")
        self.expected_model = model
        self.model_label.setText(self._model_text())

    def _model_text(self) -> str:
        if self.expected_model is None: return "Modelo de partida: —"
        model = self.expected_model.value if isinstance(self.expected_model, CardModel) else str(self.expected_model)
        return f"Modelo de partida: {model}"

    def _clear_card(self) -> None:
        placeholder = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 295">
          <rect x="8" y="8" width="584" height="279" rx="15" fill="#17283D" stroke="#38526B" stroke-dasharray="6 8"/>
          <g fill="none" stroke="#49647D" stroke-width="2"><rect x="260" y="83" width="80" height="62" rx="9"/><path d="M260 105h80M286 105v40M313 105v40M260 125h80"/></g>
          <text x="300" y="176" fill="#D0E1EF" font-family="sans-serif" font-size="18" text-anchor="middle" font-weight="bold">Cartón sin consultar</text>
          <text x="300" y="202" fill="#9BB2C8" font-family="sans-serif" font-size="13" text-anchor="middle">Ingrese un número válido y pulse Verificar.</text>
        </svg>"""
        self.card_preview.load(QByteArray(placeholder.encode("utf-8")))
        self.card_preview.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        self.card_preview.setProperty("svg_content", "")

    def _render_card(self, card: BingoCard, called_numbers: set[int] | frozenset[int]) -> None:
        svg = verification_card_svg(card, called_numbers)
        self.card_preview.load(QByteArray(svg.encode("utf-8")))
        self.card_preview.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        self.card_preview.setProperty("svg_content", svg)
        self.card_preview.update()

    def _show_public(self) -> None:
        if self._public_payload is None or self.public_window_provider is None:
            return
        # Recheck the live snapshot before presenting any past verification.
        self._refresh_live()
        if self._public_payload is None:
            return
        self._public_window = self.public_window_provider()
        self._public_window.present_public_verification(*self._public_payload)

    def closeEvent(self, event) -> None:
        if self._public_window is not None:
            self._public_window.clear_public_verification()
        super().closeEvent(event)

    def verify(self) -> VerificationRecord | None:
        serial = self.serial_input.text().strip()
        self._invalidate("VERIFICANDO CARTÓN")
        if not serial:
            self._set_status("INGRESE EL NÚMERO DEL CARTÓN")
            return None
        try:
            snapshot = self._snapshot()
        except Exception:
            self._set_status("NO SE PUDO ACTUALIZAR LA PARTIDA", "error")
            return None
        called = snapshot[0]
        try:
            if self.verification_service is not None:
                result = self.verification_service.verify(serial, called, expected_model=self.expected_model)
                self._show_operational_result(result, called)
                self.result = result
                self._verified_snapshot = snapshot
                self.serial_input.selectAll()
                return result
            if self.card_lookup is None:
                raise ValueError("No hay servicio de verificación configurado")
            card: BingoCard = self.card_lookup(serial)
            if not serial.isdigit() and serial != card.serial:
                raise ValueError("El serial no corresponde al cartón almacenado")
            expected = self.expected_model.value if isinstance(self.expected_model, CardModel) else self.expected_model
            if expected is not None and card.model.value != expected:
                raise ValueError(f"CARTÓN DE OTRO MODELO · PARTIDA: {expected} · CARTÓN: {card.model.value}")
            checked = CardCheckService.check(card, called)
            self._present_result(checked.bingo, checked.line_rows, card, called)
            self.detail_label.setText(f"Modelo: {checked.model}")
            self._verified_snapshot = snapshot
        except (KeyError, LookupError, ValueError) as exc:
            self._invalidate("✕ CARTÓN NO VÁLIDO", "error")
            self.prize_detail_label.setText(str(exc))
        self.serial_input.selectAll()
        return None

    def _present_result(self, bingo: bool, rows: tuple[int, ...], card: BingoCard, called) -> None:
        self._set_status(self._prize_message(bingo, rows, card.serial), "win" if bingo else "line" if rows else "neutral")
        self.prize_detail_label.setText(self._prize_detail(bingo, rows))
        self.payment_label.setText(self._payment_text(bingo, rows))
        missing = sorted(card.numbers - called)
        self.hits.setValue(len(card.numbers & called))
        self.hits.setFormat("%v / %m   Aciertos del cartón")
        self.missing_label.setText("Faltantes: " + (" · ".join(map(str, missing)) if missing else "Ninguno"))
        self._render_card(card, called)
        self._public_payload = (card, tuple(self.called_numbers), bingo, rows, self._payment_text(bingo, rows))
        self.public_button.setEnabled(self.public_window_provider is not None)

    @staticmethod
    def _amount(value) -> str | None:
        if value is None or isinstance(value, bool):
            return None
        try:
            amount = Decimal(str(value))
            if not amount.is_finite() or amount < 0:
                return None
            return f"USD $ {amount:,.2f}"
        except (InvalidOperation, ValueError):
            return None

    def _update_active_prizes(self) -> None:
        labels = (("line", "Línea"), ("double_line", "Doble línea"), ("bingo", "Bingo"), ("second_bingo", "Segundo bingo"))
        entries = [f"{label}: {self._amount(self._prizes.get(key + '_amount')) or 'sin monto'}"
                   for key, label in labels if self._prizes.get(key) is True]
        self.active_prizes_label.setText("\n\n".join(entries) if entries else "Sin premios configurados")

    def _payment_text(self, bingo: bool, rows: tuple[int, ...]) -> str:
        if not bingo and not rows:
            return "SIN PREMIO · No hay línea ni bingo"
        matches = []
        if rows:
            matches.append(("line", "LÍNEA"))
        if len(rows) >= 2:
            matches.append(("double_line", "DOBLE LÍNEA"))
        if bingo:
            matches.append(("bingo", "BINGO"))
            if self._prizes.get("second_bingo") is True:
                matches.append(("second_bingo", "SEGUNDO BINGO"))
        entries = []
        for key, label in reversed(matches):
            if key not in self._prizes:
                entries.append(f"{label}: Premio sin configurar")
            elif self._prizes[key] is not True:
                entries.append(f"{label}: Modalidad no activa")
            else:
                entries.append(f"{label}: {self._amount(self._prizes.get(key + '_amount')) or 'Premio sin configurar'}")
        heading = "Premios configurados · no suman ni confirman pago"
        if bingo and self._prizes.get("second_bingo") is True:
            heading += " · confirmar orden"
        return heading + "\n\n" + "\n".join(entries)

    def _show_operational_result(self, result: VerificationRecord, called) -> None:
        if result.card is None:
            raise ValueError("No se pudo recuperar la matriz original")
        self._present_result(result.bingo, result.line_rows, result.card, called)
        sale = "NO VENDIDO" if not result.sold else f"VENDIDO · {result.seller or 'SIN VENDEDOR'}"
        if result.sale_type == "serie":
            sale += " · SERIE COMPLETA"
        self.detail_label.setText(f"Serie: {result.series_id} · Cartón: {result.card_index}/6\nModelo: {result.model.value} · Estado de venta: {sale}")

    @staticmethod
    def _prize_message(bingo: bool, line_rows: tuple[int, ...], serial: str) -> str:
        if bingo: return f"★ BINGO · CARTÓN {serial} ★"
        if len(line_rows) >= 2: return f"✓ DOBLE LÍNEA · CARTÓN {serial} · FILA(S): {', '.join(str(row + 1) for row in line_rows)}"
        if line_rows: return f"✓ LÍNEA · CARTÓN {serial} · FILA(S): {', '.join(str(row + 1) for row in line_rows)}"
        return f"✕ NO HAY LÍNEA · NO HAY BINGO · CARTÓN {serial}"

    @staticmethod
    def _prize_detail(bingo: bool, line_rows: tuple[int, ...]) -> str:
        if bingo: return "★ BINGO · LOS 15 NÚMEROS ESTÁN JUGADOS ★"
        if len(line_rows) >= 2: return f"✓ HAY DOBLE LÍNEA · FILA(S): {', '.join(str(row + 1) for row in line_rows)}"
        if line_rows: return f"✓ HAY LÍNEA · FILA(S): {', '.join(str(row + 1) for row in line_rows)}"
        return "✕ NO HAY LÍNEA · NO HAY BINGO"
