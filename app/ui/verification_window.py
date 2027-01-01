from __future__ import annotations

from xml.etree import ElementTree as ET
from decimal import Decimal, InvalidOperation

from app.cards import BingoCard, CardModel
from app.printing import A4SvgRenderer, PrintStyle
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

    def __init__(self, card_lookup=None, called_numbers=None, verification_service: VerificationService | None = None, expected_model: CardModel | str | None = None, called_numbers_provider=None, expected_model_provider=None, prizes_provider=None):
        super().__init__()
        self.setWindowTitle("FB-BINGO — Verificación de cartón")
        self.resize(1050, 690)
        self.setMinimumSize(840, 590)
        self.card_lookup = card_lookup
        self.called_numbers = called_numbers if called_numbers is not None else set()
        self.called_numbers_provider = called_numbers_provider
        self.expected_model_provider = expected_model_provider
        self.prizes_provider = prizes_provider
        self._prizes = {}
        self.verification_service = verification_service
        self.expected_model = expected_model
        self.result: VerificationRecord | None = None
        self._verified_snapshot = None
        self._live_snapshot = None
        self._renderer = A4SvgRenderer(style=PrintStyle(show_qr_zone=True, show_serial=True, show_model=False))
        self.card_preview = QSvgWidget()
        self.card_preview.setMinimumHeight(250)
        self.card_preview.setProperty("svg_content", "")
        self.setStyleSheet("""
            QWidget { background:#071021; color:#F7F9FF; font-family:'Segoe UI'; }
            QWidget#Panel { background:#0E2139; border:1px solid #294B67; border-radius:14px; }
            QLabel { background:transparent; }
            QLabel#Title { font-size:27px; font-weight:900; color:#FFFFFF; }
            QLabel#Model { font-size:14px; font-weight:800; color:#8FD9FF; }
            QLabel#Hint { color:#C8DAEF; font-size:13px; }
            QLabel#Section { color:#8FD9FF; font-size:13px; font-weight:900; }
            QLineEdit { background:#06142E; border:2px solid #216CA9; border-radius:8px; color:#FFFFFF; padding:9px; font-size:23px; font-weight:900; }
            QLineEdit:focus { border-color:#FF4FA3; }
            QPushButton { min-height:43px; background:#173551; border:1px solid #3B6C90; border-radius:8px; color:#FFFFFF; font-size:18px; font-weight:800; }
            QPushButton:hover { background:#254A6A; border-color:#8FD9FF; }
            QPushButton#Verify { background:#8FD9FF; color:#09233B; border-color:#B4E7FF; font-size:15px; }
            QPushButton#Clear { font-size:13px; color:#FFD0E6; }
            QLabel#Result { font-size:20px; font-weight:900; color:#F7FAFF; background:#162C46; border-radius:10px; padding:13px; }
            QLabel#Result[tone="win"] { background:#134D43; color:#B5FFE2; border:1px solid #55D6A9; }
            QLabel#Result[tone="line"] { background:#49233D; color:#FFD3E7; border:1px solid #FF75BD; }
            QLabel#Result[tone="error"] { background:#482B27; color:#FFD7B5; border:1px solid #E89E73; }
            QLabel#Payment { font-size:18px; font-weight:900; color:#D8F8FF; background:#183A51; border:1px solid #4D91B5; border-radius:8px; padding:9px; }
            QLabel#PrizeDetail { font-size:14px; font-weight:800; color:#DDE8FF; }
            QSvgWidget { background:#FFFFFF; border:1px solid #3B6C90; border-radius:10px; }
            QProgressBar { background:#071021; border:1px solid #54708F; border-radius:7px; text-align:center; font-weight:bold; min-height:25px; color:#FFFFFF; }
            QProgressBar::chunk { background:#326B80; border-radius:6px; }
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
        self.active_prizes_label = QLabel(); self.active_prizes_label.setObjectName("Hint"); self.active_prizes_label.setWordWrap(True)
        self.live_label = QLabel(); self.live_label.setObjectName("Model"); self.live_label.setWordWrap(True)
        self.calls_label = QLabel(); self.calls_label.setObjectName("Hint"); self.calls_label.setWordWrap(True)
        self.hits = QProgressBar(); self.hits.setRange(0, 15); self.hits.setFormat("—   Aciertos del cartón")
        self.missing_label = QLabel("Los números faltantes aparecerán aquí."); self.missing_label.setObjectName("Hint"); self.missing_label.setWordWrap(True)
        button = QPushButton("VERIFICAR · ENTER"); button.setObjectName("Verify"); button.clicked.connect(self.verify)
        layout = QVBoxLayout(self); layout.setContentsMargins(18, 16, 18, 16); layout.setSpacing(10)
        title = QLabel("FB • BINGO  /  Verificación"); title.setObjectName("Title")
        layout.addWidget(title); layout.addWidget(self.model_label)
        body = QHBoxLayout(); body.setSpacing(16); layout.addLayout(body, 1)
        left_panel = QWidget(); left_panel.setObjectName("Panel"); left_panel.setFixedWidth(315); left = QVBoxLayout(left_panel); left.setContentsMargins(14, 14, 14, 14); left.setSpacing(9)
        label = QLabel("01  ·  NÚMERO O SERIAL"); label.setObjectName("Section")
        left.addWidget(label); left.addWidget(self.serial_input)
        keypad = QGridLayout(); keypad.setSpacing(7)
        for index, digit in enumerate("789456123"):
            key = QPushButton(digit); key.setObjectName("Key"+digit); key.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            key.clicked.connect(lambda checked=False, value=digit: self._key(value)); keypad.addWidget(key, index//3, index%3)
        for index, value in enumerate(("-", "0", "⌫")):
            key = QPushButton(value); key.setObjectName("KeyBackspace" if value == "⌫" else "Key"+value); key.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            key.clicked.connect(lambda checked=False, digit=value: self._key(digit)); keypad.addWidget(key, 3, index)
        left.addLayout(keypad); left.addWidget(button)
        clear = QPushButton("LIMPIAR / NUEVO CARTÓN"); clear.setObjectName("Clear"); clear.clicked.connect(self.serial_input.clear); left.addWidget(clear)
        left.addWidget(self.live_label); left.addWidget(self.calls_label); left.addWidget(self.active_prizes_label); left.addStretch(1)
        body.addWidget(left_panel, 0)
        right = QVBoxLayout(); right.setSpacing(8); body.addLayout(right, 1)
        section = QLabel("02  ·  RESULTADO Y CARTÓN ORIGINAL"); section.setObjectName("Section")
        right.addWidget(section); right.addWidget(self.result_label); right.addWidget(self.payment_label); right.addWidget(self.card_preview, 1)
        legend = QLabel("● Rosa: número cantado    •    Marco verde: línea completa"); legend.setObjectName("Hint")
        right.addWidget(legend); right.addWidget(self.hits); right.addWidget(self.missing_label); right.addWidget(self.prize_detail_label); right.addWidget(self.detail_label)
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
        self.card_preview.load(QByteArray()); self.card_preview.setProperty("svg_content", "")

    def _render_card(self, card: BingoCard, called_numbers: set[int] | frozenset[int]) -> None:
        svg = self._renderer.render_card(card, width=180.0, height=82.0)
        line_rows = self._line_rows_for_card(card, called_numbers)
        svg = self._add_called_marks(svg, called_numbers, line_rows)
        self.card_preview.load(QByteArray(svg.encode("utf-8"))); self.card_preview.setProperty("svg_content", svg); self.card_preview.update()

    @staticmethod
    def _line_rows_for_card(card: BingoCard, called_numbers: set[int] | frozenset[int]) -> tuple[int, ...]:
        called = {int(number) for number in called_numbers if isinstance(number, int) and 1 <= number <= 90}
        return tuple(
            row for row in range(3)
            if any(value is not None for value in card.grid[row])
            and all(value is None or value in called for value in card.grid[row])
        )

    @staticmethod
    def _add_called_marks(
        svg: str,
        called_numbers: set[int] | frozenset[int],
        line_rows: tuple[int, ...] = (),
    ) -> str:
        """Añade un halo visual solo a números 1–90 que ya fueron cantados, sin alterar impresión."""
        called = {int(number) for number in called_numbers if isinstance(number, int) and 1 <= number <= 90}
        root = ET.fromstring(svg)
        for parent in root.iter():
            children = list(parent)
            row_points: dict[float, list[tuple[float, float]]] = {}
            for element in children:
                if not element.tag.endswith("text") or element.text is None:
                    continue
                if element.text == "CARTÓN":
                    element.set("y", "5.0")
                    continue
                if element.text.strip().isdigit() and len(element.text.strip()) == 6:
                    element.set("font-size", "8.5")
                    continue
                try:
                    value = int(element.text.strip())
                except ValueError:
                    continue
                if not 1 <= value <= 90 or element.text.strip() != str(value):
                    continue
                if "x" not in element.attrib or "y" not in element.attrib:
                    continue
                try:
                    x = float(element.attrib["x"])
                    y = float(element.attrib["y"])
                except ValueError:
                    continue
                row_points.setdefault(round(y, 2), []).append((x, y))
                if value not in called:
                    continue
                circle = ET.Element("{http://www.w3.org/2000/svg}circle", {
                    "class": "called-number",
                    "cx": f"{x:.2f}",
                    "cy": f"{y - 2.3:.2f}",
                    "r": "6.2",
                    "fill": "#FF4FA3",
                    "fill-opacity": "0.32",
                    "stroke": "#FF4FA3",
                    "stroke-width": "0.8",
                })
                parent.insert(list(parent).index(element), circle)
                element.attrib["fill"] = "#27172A"
            if row_points and line_rows:
                row_ys = sorted(row_points)
                for row_index in line_rows:
                    if row_index >= len(row_ys):
                        continue
                    row_y = row_ys[row_index]
                    highlight = ET.Element("{http://www.w3.org/2000/svg}rect", {
                        "class": "line-row-highlight",
                        "x": "0.8",
                        "y": f"{row_y - 11.7:.2f}",
                        "width": "178.4",
                        "height": "17.0",
                        "rx": "2.5",
                        "fill": "none",
                        "stroke": "#147D74",
                        "stroke-width": "1.1",
                    })
                    parent.append(highlight)
        return ET.tostring(root, encoding="unicode")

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
        self.active_prizes_label.setText("Premios activos de esta partida:\n" + "\n".join(entries) if entries else "Premios activos: sin configurar")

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
        return heading + "\n" + "   |   ".join(entries)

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
