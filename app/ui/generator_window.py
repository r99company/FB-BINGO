from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QPageSize, QPainter
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QProgressDialog,
    QToolButton, QVBoxLayout, QWidget,
)

from app.cards import BingoCard, CardModel
from app.database import SQLiteSeriesRepository
from app.printing import A4SvgRenderer, PrintStyle
from app.printing.qt_page import paint_svg_page, prepare_print_fonts
from app.printing.qr import load_portal_url, save_portal_url
from app.production import DuplicateProductionError, ProductionService
from app.settings.paths import database_path


GENERATOR_QSS = """
QWidget { background:#030814; color:#F7FAFF; font-family:'Segoe UI'; font-size:11px; }
QGroupBox { background:#091A2D; border:1px solid #1D5A80; border-radius:12px; margin-top:24px; padding:18px 10px 10px 10px; font-weight:700; color:#F7FAFF; }
QGroupBox::title { subcontrol-origin:margin; left:0px; top:0px; padding:7px 12px; color:#FFFFFF; background:#0878BE; border-top-left-radius:10px; border-top-right-radius:10px; font-size:11px; font-weight:900; }
QGroupBox#GeneratorControls::title { background:#C82E89; }
QLabel { color:#F0F7FF; background:transparent; }
QLabel#Muted { color:#8FD9FF; font-size:10px; }
QLineEdit, QSpinBox, QComboBox { background:#04152C; color:#FFFFFF; border:1px solid #0879BF; border-radius:6px; padding:7px 9px; min-height:24px; selection-background-color:#0878BE; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border:2px solid #FF4DB7; }
QComboBox::drop-down { border:0; width:24px; }
QComboBox QAbstractItemView { background:#061329; color:#FFFFFF; selection-background-color:#A51668; border:1px solid #0B78B9; }
QPushButton { background:#06152B; color:#8FD9FF; border:1px solid #0878BE; border-radius:7px; padding:9px 12px; min-height:24px; font-weight:800; }
QPushButton:hover { background:#0A2845; border-color:#13D8FF; }
QPushButton:disabled { background:#101C2D; color:#60758B; border-color:#263D52; }
QPushButton#Primary { background:#0878BE; border:1px solid #00D9FF; color:#FFFFFF; font-weight:900; }
QPushButton#Primary:hover { background:#0A91D2; border-color:#FFFFFF; }
QPushButton#Secondary { background:#241331; border:1px solid #FF49B5; color:#FF8ACD; }
QPushButton#Secondary:hover { background:#42153A; border-color:#FFFFFF; }
QToolButton { background:#06152B; color:#8FD9FF; border:1px solid #1D5A80; border-radius:6px; padding:8px 10px; font-weight:900; text-align:left; }
QToolButton:hover { background:#0A2845; border-color:#0878BE; }
QSvgWidget { background:#091A2D; border:1px solid #1D5A80; border-radius:8px; }
QCheckBox { color:#F0F7FF; spacing:8px; }
QCheckBox::indicator { width:16px; height:16px; }
QCheckBox::indicator:unchecked { border:1px solid #8FD9FF; border-radius:4px; background:#04152C; }
QCheckBox::indicator:checked { border:1px solid #FF4DB7; border-radius:4px; background:#FF4DB7; }
"""


class GeneratorWidget(QWidget):
    """Selecciona series existentes para impresión y genera solo rangos nuevos."""

    def __init__(self, repository: SQLiteSeriesRepository | None = None, max_cards: int = 30_000) -> None:
        super().__init__()
        self.setWindowTitle("FB-BINGO — Generador e impresión")
        self.setMinimumSize(1100, 780)
        self.setStyleSheet(GENERATOR_QSS)
        self.repository = repository or SQLiteSeriesRepository(database_path())
        self.production_service = ProductionService(self.repository, max_cards=max_cards)
        self._cards: tuple[BingoCard, ...] = ()
        self._loaded_start_card: int | None = None
        self._loaded_card_count: int | None = None
        self._logo_path: str | None = None
        self._svg = ""
        self._printing = False
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(16)

        controls = QGroupBox("GENERACIÓN DE SERIES")
        controls.setObjectName("GeneratorControls")
        controls.setMinimumWidth(390)
        form = QFormLayout(controls)

        self.model = QComboBox()
        self.model.addItem("Modelo A · PRINCIPAL · 1–2 por columna", CardModel.A.value)
        self.model.addItem("Modelo B · ESPECIAL · 0–3 por columna", CardModel.B.value)
        self.model.setToolTip(
            "Modelo A (principal): cada columna contiene de 1 a 2 números.\n"
            "Modelo B (especial): cada columna puede contener de 0 a 3 números."
        )

        self.start_card = QSpinBox()
        self.start_card.setRange(1, self.production_service.max_cards)
        self.start_card.setSingleStep(6)
        self.start_card.setValue(1)
        self.start_card.valueChanged.connect(self._normalize_start)

        self.series_count = QSpinBox()
        self.series_count.setRange(1, self.production_service.max_cards // 6)
        self.series_count.setValue(1)
        self.series_count.setSingleStep(1)
        self.series_count.valueChanged.connect(self._update_range_label)

        self.range_label = QLabel(); self.range_label.setObjectName("Muted")
        self.cards_label = QLabel(); self.cards_label.setObjectName("Muted")
        self.pages_label = QLabel(); self.pages_label.setObjectName("Muted"); self.pages_label.setWordWrap(True)
        form.addRow("Comenzar desde cartón", self.start_card)
        form.addRow("Cantidad de series", self.series_count)
        form.addRow("Modelo", self.model)
        form.addRow("Rango", self.range_label)
        form.addRow("Cartones seleccionados", self.cards_label)
        form.addRow("Hojas A4", self.pages_label)

        next_free = QPushButton("PRÓXIMA SERIE LIBRE")
        next_free.setObjectName("Secondary"); next_free.clicked.connect(self._select_next_free)
        form.addRow(next_free)

        self.generate_button = QPushButton("CARGAR / GENERAR SERIES")
        self.generate_button.setObjectName("Primary"); self.generate_button.clicked.connect(self.generate_series)
        print_button = QPushButton("IMPRIMIR SERIES GENERADAS")
        print_button.setObjectName("Primary"); print_button.clicked.connect(self.print_a4)
        print_button.setToolTip("Imprime o reimprime el rango cargado; selecciona las copias en el diálogo de impresión.")
        preview = QPushButton("VISTA PREVIA A4")
        preview.setObjectName("Secondary"); preview.clicked.connect(self.preview_a4)
        save = QPushButton("GUARDAR A4 (SVG)")
        save.setObjectName("Secondary"); save.clicked.connect(self.save_a4)
        form.addRow(self.generate_button); form.addRow(print_button); form.addRow(preview); form.addRow(save)

        advanced_toggle = QToolButton(); advanced_toggle.setText("OPCIONES AVANZADAS")
        advanced_toggle.setCheckable(True); advanced_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        form.addRow(advanced_toggle)
        advanced = QWidget(); advanced_form = QFormLayout(advanced)
        self.empty_color = QLineEdit("#F7DDE7")
        self.accent_color = QLineEdit("#FF4FA3")
        self.secondary_color = QLineEdit("#8FD9FF")
        self.qr = QComboBox(); self.qr.addItem("SIN QR — sin zona reservada", False); self.qr.addItem("CON QR — consulta de cartón", True); self.qr.setCurrentIndex(1)
        self.portal_url = QLineEdit(load_portal_url())
        self.portal_url.setPlaceholderText("https://mi-portal.example/")
        self.portal_url.setToolTip("URL HTTPS de consulta. Cada cartón agrega su serial completo; no acredita compra.")
        save_url = QPushButton("GUARDAR URL QR")
        save_url.clicked.connect(self._save_portal_qr)
        advanced_form.addRow("Portal QR", self.portal_url)
        advanced_form.addRow(save_url)
        self.duplicate_column = QCheckBox("Dos columnas iguales (6 únicos / 12 físicos)")
        self.duplicate_column.setToolTip("Activado: copia idéntica de cada cartón a la derecha. Desactivado: hasta 12 cartones distintos por hoja.")
        self.duplicate_column.setChecked(True)
        self.duplicate_column.toggled.connect(self._on_print_layout_changed)
        form.insertRow(6, "Distribución A4", self.duplicate_column)
        self.logo = QLabel("Sin logo seleccionado"); self.logo.setObjectName("Muted"); self.logo.setWordWrap(True)
        logo_button = QPushButton("SELECCIONAR LOGO"); logo_button.setObjectName("Secondary"); logo_button.clicked.connect(self._choose_logo)
        advanced_form.addRow("Color espacios", self.empty_color); advanced_form.addRow("Color principal", self.accent_color)
        advanced_form.addRow("Color secundario", self.secondary_color); advanced_form.addRow("QR", self.qr)
        advanced_form.addRow(self.logo, logo_button)
        advanced.setVisible(False); advanced_toggle.toggled.connect(advanced.setVisible); form.addRow(advanced)

        layout.addWidget(controls)

        preview_panel = QGroupBox("VISTA PREVIA — CARTONES A4")
        preview_panel.setObjectName("PreviewPanel")
        preview_layout = QVBoxLayout(preview_panel)
        self.preview_widget = QSvgWidget(); self.preview_widget.setMinimumSize(620, 700)
        preview_layout.addWidget(self.preview_widget, 1)
        self.preview_label = QLabel("Elige el inicio y cuántas series deseas cargar para imprimir.")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter); self.preview_label.setObjectName("Muted"); self.preview_label.setWordWrap(True)
        preview_layout.addWidget(self.preview_label); layout.addWidget(preview_panel, 1)
        self._update_range_label()

    def _normalize_start(self, value: int) -> None:
        normalized = ((value - 1) // 6) * 6 + 1
        if normalized != value:
            self.start_card.blockSignals(True)
            self.start_card.setValue(normalized)
            self.start_card.blockSignals(False)
        self._update_range_label()

    def _select_next_free(self) -> None:
        if not self.generate_button.isEnabled():
            return
        try:
            count = self.series_count.value() * 6
            self.start_card.setValue(self.production_service.next_generation_start(count))
            self.preview_label.setText("Siguiente bloque libre seleccionado.")
        except ValueError as exc:
            QMessageBox.warning(self, "No hay espacio", str(exc))

    def _update_range_label(self) -> None:
        start = self.start_card.value()
        series = self.series_count.value()
        count = series * 6
        end = start + count - 1
        if end > self.production_service.max_cards:
            self.range_label.setText("Supera la capacidad de 30.000 cartones")
            self.cards_label.setText("—"); self.pages_label.setText("—"); return
        self.range_label.setText(f"{start:,} – {end:,}")
        self.cards_label.setText(f"{count:,} ({series:,} series × 6)")
        pages = series if self.duplicate_column.isChecked() else (series + 1) // 2
        duplicate = self.duplicate_column.isChecked()
        physical = count * (2 if duplicate else 1)
        per_sheet = "6 únicos / 12 físicos" if duplicate else "Hasta 12 distintos"
        self.pages_label.setText(f"{pages:,} hojas por copia · {physical:,} físicos\n{per_sheet} por hoja")

    def _on_print_layout_changed(self) -> None:
        self._update_range_label()
        self._svg = ""
        if self._cards and self._loaded_start_card == self.start_card.value() and self._loaded_card_count == self.series_count.value() * 6:
            self._render_preview()

    def _choose_logo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Seleccionar logo FB-BINGO", "", "Imágenes (*.png *.jpg *.jpeg)")
        if path:
            self._logo_path = path; self.logo.setText(Path(path).name)
            if self._cards: self._render_preview()

    def _save_portal_qr(self):
        try:
            save_portal_url(self.portal_url.text())
            if self._cards:
                self._render_preview()
            self.preview_label.setText("URL QR guardada; los cartones conservan sus números y seriales.")
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Portal QR", str(exc))

    def _style(self) -> PrintStyle:
        return PrintStyle(empty_cell_color=self.empty_color.text().strip() or "#F7DDE7", accent_color=self.accent_color.text().strip() or "#FF4FA3", secondary_accent_color=self.secondary_color.text().strip() or "#8FD9FF", logo_path=self._logo_path, show_model=False, show_serial=True, show_qr_zone=bool(self.qr.currentData()), portal_base_url=load_portal_url())

    def _requested_range(self) -> tuple[int, int, int]:
        start = self.start_card.value(); count = self.series_count.value() * 6; end = start + count - 1
        if start < 1 or (start - 1) % 6 != 0: raise ValueError("El inicio debe ser 1, 7, 13, 19…; siempre el primer cartón de una serie")
        if end > self.production_service.max_cards: raise ValueError(f"El rango supera la capacidad de {self.production_service.max_cards:,} cartones")
        return start, end, count

    def _load_requested_cards(self, start_card: int, end_card: int) -> None:
        cards = self.repository.get_cards_range(start_card, end_card)
        expected = self.production_service._expected_serials(start_card, end_card)
        if [card.serial for card in cards] != expected:
            raise DuplicateProductionError("El rango contiene seriales incompatibles; no se regenerará ni se imprimirá")
        self._cards = tuple(cards); self._loaded_start_card = start_card; self._loaded_card_count = len(self._cards); self._svg = ""

    def _range_is_persisted(self, start_card: int, end_card: int) -> bool:
        try:
            self._load_requested_cards(start_card, end_card)
            return True
        except (ValueError, KeyError):
            return False

    def generate_series(self) -> None:
        if not self.generate_button.isEnabled():
            return
        controls = (self.start_card, self.series_count, self.model)
        previous_enabled = [control.isEnabled() for control in controls]
        try:
            # No conservar datos imprimibles de una carga previa si falla esta.
            self._cards = (); self._loaded_start_card = None; self._loaded_card_count = None; self._svg = ""
            self.preview_widget.load(QByteArray())
            start, end, count = self._requested_range(); model = CardModel(self.model.currentData())
            self.generate_button.setEnabled(False); self.generate_button.setText("CARGANDO / GENERANDO…")
            for control in controls:
                control.setEnabled(False)
            self.preview_label.setText(f"Preparando {self.series_count.value():,} series · {count:,} cartones…"); QApplication.processEvents()

            # Los rangos ya persistidos son la biblioteca maestra. Se cargan
            # directamente y nunca pasan por una nueva semilla/generación.
            try:
                self._load_requested_cards(start, end)
            except (ValueError, KeyError):
                lot = self.production_service.create_lot(start, end, model=model, operator="generador-ui")
                def progress(done: int) -> None:
                    self.preview_label.setText(f"Generando… {done:,} / {count:,} cartones"); QApplication.processEvents()
                result = self.production_service.generate_lot(lot.lot_id, progress_callback=progress)
                self._load_requested_cards(start, end)
                self._render_preview()
                self.preview_label.setText(f"NUEVO BLOQUE GENERADO · {result.series_count:,} series · {result.card_count:,} cartones · {start:,}–{end:,}. Puedes imprimir.")
                return

            # Reimpresión: el modelo de los datos guardados manda, incluso si
            # el selector quedó con A al reiniciar y el lote se generó con B.
            models = {card.model for card in self._cards}
            if len(models) == 1:
                saved_model = next(iter(models))
                self.model.setCurrentIndex(self.model.findData(saved_model.value))
            actual = " / ".join(sorted(card_model.value for card_model in models))
            self._render_preview()
            self.preview_label.setText(f"SERIES CARGADAS · Modelo {actual} · {count:,} cartones · {start:,}–{end:,}. LISTAS PARA REIMPRESIÓN.")
        except DuplicateProductionError as exc:
            self._cards = (); self._loaded_start_card = None; self._loaded_card_count = None; self._svg = ""
            self.preview_widget.load(QByteArray())
            self.preview_label.setText("NO SE CARGÓ EL LOTE · Los cartones existentes se conservan.")
            QMessageBox.warning(self, "Generación detenida", str(exc))
        except (ValueError, RuntimeError, KeyError) as exc:
            self._cards = (); self._loaded_start_card = None; self._loaded_card_count = None; self._svg = ""
            self.preview_widget.load(QByteArray())
            self.preview_label.setText("NO SE CARGÓ EL LOTE · Revisa el rango seleccionado.")
            QMessageBox.warning(self, "No se pudo preparar", str(exc))
        finally:
            for control, enabled in zip(controls, previous_enabled):
                control.setEnabled(enabled)
            self.generate_button.setEnabled(True); self.generate_button.setText("CARGAR / GENERAR SERIES")

    def _cards_for_page(self, offset: int) -> tuple[tuple[BingoCard, ...], tuple[BingoCard, ...] | None]:
        if not self._cards: raise ValueError("Primero carga o genera las series")
        left = self._cards[offset:offset + 6]
        if len(left) != 6: raise ValueError("Cada página debe comenzar con una serie completa de 6 cartones")
        if self.duplicate_column.isChecked(): return left, left
        right = self._cards[offset + 6:offset + 12]
        return left, right if len(right) == 6 else None

    def _render_preview(self) -> None:
        left, right = self._cards_for_page(0)
        renderer = A4SvgRenderer(style=self._style())
        self._svg = renderer.render_columns(left, right, duplicate_column=right is left) if right is not None else renderer.render(left)
        self.preview_widget.load(self._svg.encode("utf-8"))

    def preview_a4(self) -> None:
        try:
            start, _, count = self._requested_range()
            if self._loaded_start_card != start or self._loaded_card_count != count: raise ValueError("Primero pulsa CARGAR / GENERAR SERIES para ese rango")
            self._render_preview(); self.preview_label.setText("Vista previa de la primera hoja A4 · " + ("6 cartones repetidos en dos columnas." if self.duplicate_column.isChecked() else "Hasta 12 cartones distintos."))
        except (ValueError, OSError) as exc: QMessageBox.warning(self, "Error de vista previa", str(exc))

    def print_a4(self) -> None:
        if self._printing:
            return
        self._printing = True
        progress = None
        try:
            start, _, count = self._requested_range()
            if self._loaded_start_card != start or self._loaded_card_count != count: raise ValueError("Primero pulsa CARGAR / GENERAR SERIES para ese rango")
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            dialog = QPrintDialog(printer, self)
            dialog.setWindowTitle("Imprimir rango de cartones cargado · A4")
            # El intervalo de cartones se elige en el generador, no en el
            # diálogo del controlador: impedir filtros que el bucle no aplica.
            for option in (QPrintDialog.PrintDialogOption.PrintPageRange,
                           QPrintDialog.PrintDialogOption.PrintSelection,
                           QPrintDialog.PrintDialogOption.PrintCurrentPage):
                dialog.setOption(option, False)
            dialog.setPrintRange(QPrintDialog.PrintRange.AllPages)
            if dialog.exec() != QPrintDialog.DialogCode.Accepted:
                self.preview_label.setText("IMPRESIÓN CANCELADA · No se inició un nuevo trabajo.")
                return
            if printer.printRange() != QPrinter.PrintRange.AllPages:
                raise ValueError("Selecciona Todas las páginas; ajusta los cartones desde el rango del generador")
            if not printer.isValid():
                raise RuntimeError("Selecciona una impresora o destino PDF válido")
            if printer.pageLayout().pageSize().id() != QPageSize.PageSizeId.A4:
                raise ValueError("Selecciona papel A4 (210 × 297 mm) en el diálogo de impresión")
            prepare_print_fonts()
            if printer.outputFormat() == QPrinter.OutputFormat.PdfFormat:
                # Selecting PDF switches the print engine. Enable embedding on
                # the final engine to preserve selectable serials and numbers.
                printer.setFontEmbeddingEnabled(True)
            # Snapshot the selection and style; printing never writes to the database.
            cards = self._cards
            duplicate = self.duplicate_column.isChecked()
            step = 6 if duplicate else 12
            copies = max(1, printer.copyCount())
            printer.setCopyCount(1)
            pages_per_copy = (count + step - 1) // step
            total_pages = pages_per_copy * copies
            renderer = A4SvgRenderer(style=self._style())
            progress = QProgressDialog("Preparando impresión…", "Cancelar", 0, total_pages, self)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.setAutoClose(False)
            progress.setAutoReset(False)
            progress.show()
            painter = QPainter()
            if not painter.begin(printer):
                raise RuntimeError("No se pudo iniciar el trabajo de impresión")
            pages = 0
            try:
                cancelled = False
                for page in range(total_pages):
                    progress.setLabelText(f"Preparando hoja {page + 1:,} / {total_pages:,}")
                    progress.setValue(page)
                    QApplication.processEvents()
                    if progress.wasCanceled():
                        cancelled = True
                        printer.abort()
                        break
                    offset = (page % pages_per_copy) * step
                    left = cards[offset:offset + 6]
                    right = left if duplicate else cards[offset + 6:offset + 12]
                    svg = renderer.render_columns(left, right, duplicate_column=duplicate) if len(right) == 6 else renderer.render(left)
                    if pages and not printer.newPage():
                        raise RuntimeError("La impresora no pudo crear una nueva página A4")
                    paint_svg_page(svg, painter)
                    pages += 1
            finally:
                ended = painter.end()
            if cancelled:
                self.preview_label.setText(f"IMPRESIÓN CANCELADA · {pages:,} hojas preparadas; verifica qué salió antes de reintentar.")
                return
            progress.setValue(total_pages)
            if not ended or printer.printerState() in (
                QPrinter.PrinterState.Aborted, QPrinter.PrinterState.Error
            ):
                raise RuntimeError("No se pudo finalizar el trabajo de impresión; comprueba si se imprimió alguna hoja antes de reintentar")
            if printer.outputFormat() == QPrinter.OutputFormat.PdfFormat:
                status = "EXPORTACIÓN PDF FINALIZADA"
            else:
                status = "TRABAJO DE IMPRESIÓN ENVIADO"
            self.preview_label.setText(f"{status} · {pages:,} hojas A4 · {count:,} cartones únicos · {count * (2 if duplicate else 1) * copies:,} físicos · {copies:,} copia(s). Los cartones quedan disponibles para futuras reimpresiones.")
        except (ValueError, OSError, RuntimeError, KeyError) as exc:
            if progress is not None:
                progress.close()
            self.preview_label.setText("IMPRESIÓN NO CONFIRMADA · Revisa el aviso antes de reintentar.")
            QMessageBox.warning(self, "Error de impresión", str(exc))
        finally:
            if progress is not None:
                progress.close()
                progress.deleteLater()
            self._printing = False

    def save_a4(self) -> None:
        try:
            start, _, count = self._requested_range()
            if self._loaded_start_card != start or self._loaded_card_count != count: raise ValueError("Primero carga o genera las series")
            if not self._svg: self._render_preview()
            path, _ = QFileDialog.getSaveFileName(self, "Guardar primera hoja A4", f"fb_bingo_series_{start}-{start + 5}.svg", "SVG (*.svg)")
            if path: Path(path).write_text(self._svg, encoding="utf-8")
        except (ValueError, OSError) as exc: QMessageBox.warning(self, "Error al guardar", str(exc))


GeneratorWindow = GeneratorWidget
