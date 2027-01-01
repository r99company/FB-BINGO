from __future__ import annotations

from collections.abc import Callable
import json

from app.cards import CardModel, SeriesGenerator
from app.database import SQLiteSeriesRepository
from .models import DEFAULT_PRODUCTION_CAPACITY, ProductionLot, plan_lot


class DuplicateProductionError(RuntimeError):
    """La biblioteca existente está incompleta o es internamente inconsistente."""


class ProductionService:
    """Generación persistente de series; el mismo rango siempre conserva sus cartones."""

    RECENT_LAYOUT_WINDOW = 60
    # Una distancia de 6 entre máscaras no es matemáticamente compatible con
    # seis cartones A de una misma serie: cada máscara A tiene tres columnas
    # con un solo número y las seis máscaras no pueden ser todas disjuntas.
    # Distancia 2 sigue evitando repetir exactamente la misma distribución.
    MIN_RECENT_LAYOUT_DISTANCE = 2
    MAX_LAYOUT_RETRIES = 48

    def __init__(self, repository: SQLiteSeriesRepository, generator: SeriesGenerator | None = None, max_cards: int = DEFAULT_PRODUCTION_CAPACITY) -> None:
        if max_cards < 1:
            raise ValueError("La capacidad de producción debe ser positiva")
        self.repository = repository
        self.generator = generator or SeriesGenerator(max_serial=max_cards)
        self.max_cards = max_cards
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        with self.repository._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS production_lots (
                    lot_id INTEGER PRIMARY KEY,
                    start_card INTEGER NOT NULL,
                    end_card INTEGER NOT NULL,
                    series_count INTEGER NOT NULL,
                    model TEXT NOT NULL,
                    operator TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_production_range ON production_lots(start_card, end_card);
                """
            )

    @staticmethod
    def _lot_from_row(row) -> ProductionLot:
        return ProductionLot(
            lot_id=int(row["lot_id"]), start_card=int(row["start_card"]), end_card=int(row["end_card"]),
            series_count=int(row["series_count"]), model=CardModel(row["model"]), operator=row["operator"],
            status=row["status"], created_at=row["created_at"],
        )

    def _existing_serials_for_range(self, start_card: int, end_card: int) -> list[str]:
        with self.repository._connect() as db:
            rows = db.execute(
                "SELECT serial FROM cards WHERE CAST(substr(serial, -6) AS INTEGER) BETWEEN ? AND ? ORDER BY CAST(substr(serial, -6) AS INTEGER)",
                (start_card, end_card),
            ).fetchall()
        return [str(row["serial"]) for row in rows]

    @staticmethod
    def _expected_serials(start_card: int, end_card: int, series_id: str | None = None) -> list[str]:
        if series_id is None:
            return [f"{((number - 1) // 6 + 1):04d}-{number:06d}" for number in range(start_card, end_card + 1)]
        return [f"{series_id}-{number:06d}" for number in range(start_card, end_card + 1)]

    def _range_is_fully_persisted(self, start_card: int, end_card: int) -> bool:
        persisted = self._existing_serials_for_range(start_card, end_card)
        return bool(persisted) and persisted == self._expected_serials(start_card, end_card)

    def _series_is_persisted(self, series_id: str, serial_start: int, model: CardModel) -> bool:
        """Comprueba una serie existente sin reutilizar silenciosamente una numeración/modelo distinto."""
        key = f"{int(series_id):04d}" if str(series_id).strip().isdigit() else str(series_id).strip()
        try:
            series = self.repository.get(key)
        except KeyError:
            # get() also reports missing when a known series is incomplete.
            # Never treat a damaged persisted series as a new free series.
            with self.repository._connect() as db:
                exists = db.execute("SELECT 1 FROM series WHERE series_id = ?", (key,)).fetchone()
            if exists or self._existing_serials_for_range(serial_start, serial_start + 5):
                raise DuplicateProductionError(
                    f"La serie {key} está incompleta o tiene seriales incompatibles. "
                    "Conserva la base de datos y revisa la copia de seguridad; no se regenerará."
                )
            return False
        expected = self._expected_serials(serial_start, serial_start + 5, key)
        actual = [card.serial for card in series.cards]
        if actual != expected:
            raise DuplicateProductionError(
                f"La serie {key} ya existe con seriales incompatibles; no se reutiliza silenciosamente"
            )
        if any(card.model is not model for card in series.cards):
            raise DuplicateProductionError(f"La serie {key} ya existe con un modelo distinto al solicitado")
        return True

    @staticmethod
    def _canonical_series_ranges(start_card: int, end_card: int):
        first_series = (start_card - 1) // 6 + 1
        last_series = (end_card - 1) // 6 + 1
        for series_number in range(first_series, last_series + 1):
            canonical_start = (series_number - 1) * 6 + 1
            yield f"{series_number:04d}", canonical_start, canonical_start + 5

    @staticmethod
    def _layout_signature(card) -> str:
        return json.dumps(card.grid, separators=(",", ":"), ensure_ascii=False)

    @staticmethod
    def _layout_mask(card):
        return tuple(tuple(cell is not None for cell in row) for row in card.grid)

    @staticmethod
    def _mask_distance(first, second) -> int:
        return sum(left != right for row_left, row_right in zip(first, second) for left, right in zip(row_left, row_right))

    def _candidate_is_unique_and_dynamic(self, series, used_layouts: set[str], recent_masks: list) -> bool:
        signatures = [self._layout_signature(card) for card in series.cards]
        if len(signatures) != len(set(signatures)) or any(signature in used_layouts for signature in signatures):
            return False
        masks = [self._layout_mask(card) for card in series.cards]
        for left in range(len(masks)):
            for right in range(left + 1, len(masks)):
                if self._mask_distance(masks[left], masks[right]) < self.MIN_RECENT_LAYOUT_DISTANCE:
                    return False
        if any(self._mask_distance(mask, previous) < self.MIN_RECENT_LAYOUT_DISTANCE for mask in masks for previous in recent_masks):
            return False
        return True

    def create_lot(self, start_card: int, end_card: int, model: CardModel = CardModel.A, operator: str = "") -> ProductionLot:
        planned = plan_lot(start_card, end_card, model=model, operator=operator, max_cards=self.max_cards)
        with self.repository._connect() as db:
            # Reabrir el mismo lote (también tras un fallo o reinicio) conserva
            # su identidad y estado. BEGIN IMMEDIATE serializa la selección/alta.
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                """SELECT * FROM production_lots
                   WHERE start_card = ? AND end_card = ? AND model = ?
                   ORDER BY CASE WHEN status IN ('generated', 'printed') THEN 0 ELSE 1 END,
                            lot_id LIMIT 1""",
                (planned.start_card, planned.end_card, planned.model.value),
            ).fetchone()
            if existing is not None:
                return self._lot_from_row(existing)
            row = db.execute("SELECT COALESCE(MAX(lot_id), 0) + 1 AS next_id FROM production_lots").fetchone()
            lot = ProductionLot(
                lot_id=int(row["next_id"]), start_card=planned.start_card, end_card=planned.end_card,
                series_count=planned.series_count, model=planned.model, operator=planned.operator,
                status=planned.status, created_at=planned.created_at,
            )
            db.execute(
                "INSERT INTO production_lots(lot_id,start_card,end_card,series_count,model,operator,status,created_at) VALUES (?,?,?,?,?,?,?,?)",
                (lot.lot_id, lot.start_card, lot.end_card, lot.series_count, lot.model.value, lot.operator, lot.status, lot.created_at),
            )
        return lot

    def next_generation_start(self, card_count: int = 6) -> int:
        if card_count < 6 or card_count % 6:
            raise ValueError("La nueva producción debe usar una cantidad múltiplo de 6")
        # Find a contiguous block without reusing cards or any previously
        # completed lot, even if its cards are missing from the library.
        # Failed/planned requests with no cards do not reserve a range forever.
        with self.repository._connect() as db:
            occupied = {
                (int(row["number"]) - 1) // 6
                for row in db.execute(
                    "SELECT CAST(substr(serial, -6) AS INTEGER) AS number FROM cards"
                )
                if 1 <= int(row["number"]) <= self.max_cards
            }
            for row in db.execute(
                "SELECT start_card, end_card FROM production_lots WHERE status IN ('generated', 'printed')"
            ):
                first = max(0, (int(row["start_card"]) - 1) // 6)
                last = min((self.max_cards - 1) // 6, (int(row["end_card"]) - 1) // 6)
                occupied.update(range(first, last + 1))
        needed = card_count // 6
        run = 0
        for index in range(self.max_cards // 6):
            run = 0 if index in occupied else run + 1
            if run == needed:
                return (index - needed + 1) * 6 + 1
        raise ValueError(f"No hay un bloque de {card_count:,} cartones libres hasta {self.max_cards:,}")

    def get_lot(self, lot_id: int) -> ProductionLot:
        with self.repository._connect() as db:
            row = db.execute("SELECT * FROM production_lots WHERE lot_id = ?", (lot_id,)).fetchone()
        if row is None:
            raise KeyError(f"Lote no encontrado: {lot_id}")
        return self._lot_from_row(row)

    def _set_status(self, lot_id: int, status: str) -> None:
        with self.repository._connect() as db:
            db.execute("UPDATE production_lots SET status = ? WHERE lot_id = ?", (status, lot_id))

    def _generate_candidate(self, series_id: str, model: CardModel, serial_start: int, variant: int):
        try:
            return self.generator.generate(series_id, model, serial_start=serial_start, variant=variant)
        except TypeError as exc:
            if "variant" not in str(exc):
                raise
            return self.generator.generate(series_id, model, serial_start=serial_start)

    def generate_lot(self, lot_id: int, progress_callback: Callable[[int], None] | None = None) -> ProductionLot:
        lot = self.get_lot(lot_id)
        if lot.status in {"generated", "printed"}:
            if not self._range_is_fully_persisted(lot.start_card, lot.end_card):
                raise DuplicateProductionError(
                    "El lote ya generado está incompleto. No se regenerará ni se alterará; "
                    "revisa la copia de seguridad."
                )
            for series_id, canonical_start, _ in self._canonical_series_ranges(lot.start_card, lot.end_card):
                if not self._series_is_persisted(series_id, canonical_start, lot.model):
                    raise DuplicateProductionError(f"La serie {series_id} falta en el lote guardado")
            if progress_callback:
                progress_callback(lot.card_count)
            return ProductionLot(lot_id=lot.lot_id, start_card=lot.start_card, end_card=lot.end_card,
                                  series_count=lot.series_count, model=lot.model, operator=lot.operator,
                                  status=lot.status, created_at=lot.created_at)

        # An overlapping request must not recreate any lost series belonging
        # to a previously completed lot, even when its selected model differs.
        with self.repository._connect() as db:
            protected = db.execute(
                """SELECT * FROM production_lots
                   WHERE status IN ('generated', 'printed')
                   AND start_card <= ? AND end_card >= ?""",
                (lot.end_card, lot.start_card),
            ).fetchall()
        for row in protected:
            previous = self._lot_from_row(row)
            if not self._range_is_fully_persisted(previous.start_card, previous.end_card):
                raise DuplicateProductionError(
                    f"El lote guardado {previous.lot_id} está incompleto; no se regenerará. "
                    "Revisa la copia de seguridad."
                )
        self._set_status(lot_id, "generating")
        completed = 0
        used_layouts = self.repository.get_grid_signatures()
        recent_masks = [self._layout_mask(card) for card in self.repository.get_recent_cards(self.RECENT_LAYOUT_WINDOW)]
        try:
            # Validate every saved series before writing anything, so a model
            # conflict or partial series later in the range cannot leave newly
            # generated cards preceding an invalid range.
            persisted = {
                series_id: self._series_is_persisted(series_id, canonical_start, lot.model)
                for series_id, canonical_start, _ in self._canonical_series_ranges(lot.start_card, lot.end_card)
            }
            for series_id, canonical_start, canonical_end in self._canonical_series_ranges(lot.start_card, lot.end_card):
                if canonical_end > self.max_cards:
                    raise ValueError(f"La serie {series_id} supera la capacidad de {self.max_cards:,} cartones")
                if not persisted[series_id]:
                    series = None
                    variant = 0
                    for _ in range(self.MAX_LAYOUT_RETRIES):
                        candidate = self._generate_candidate(series_id, lot.model, canonical_start, variant)
                        variant += 1
                        if self._candidate_is_unique_and_dynamic(candidate, used_layouts, recent_masks):
                            series = candidate
                            break
                    if series is None:
                        raise DuplicateProductionError(f"No se pudo encontrar una distribución nueva para la serie {series_id}")
                    try:
                        self.repository.save(series)
                    except ValueError as exc:
                        raise DuplicateProductionError(str(exc)) from exc
                    masks = [self._layout_mask(card) for card in series.cards]
                    used_layouts.update(self._layout_signature(card) for card in series.cards)
                    recent_masks.extend(masks)
                    if len(recent_masks) > self.RECENT_LAYOUT_WINDOW:
                        recent_masks[:] = recent_masks[-self.RECENT_LAYOUT_WINDOW:]
                overlap_start = max(lot.start_card, canonical_start)
                overlap_end = min(lot.end_card, canonical_end)
                completed += max(0, overlap_end - overlap_start + 1)
                if progress_callback:
                    progress_callback(completed)
        except Exception:
            self._set_status(lot_id, "failed")
            raise
        self._set_status(lot_id, "generated")
        return ProductionLot(lot_id=lot.lot_id, start_card=lot.start_card, end_card=lot.end_card,
                              series_count=lot.series_count, model=lot.model, operator=lot.operator,
                              status="generated", created_at=lot.created_at)

    def mark_printed(self, lot_id: int) -> ProductionLot:
        lot = self.get_lot(lot_id)
        if lot.status == "printed":
            return lot
        if lot.status != "generated":
            raise ValueError("El lote debe estar generado antes de marcarlo como impreso")
        self._set_status(lot_id, "printed")
        return ProductionLot(lot_id=lot.lot_id, start_card=lot.start_card, end_card=lot.end_card,
                             series_count=lot.series_count, model=lot.model, operator=lot.operator,
                             status="printed", created_at=lot.created_at)
