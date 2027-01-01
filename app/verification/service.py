from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.cards import BingoCard, CardModel

from .check import CardCheckService

if TYPE_CHECKING:
    from app.database.series_repository import SQLiteSeriesRepository
    from app.sales.service import SalesService


@dataclass(frozen=True)
class VerificationRecord:
    """Resultado operativo de verificar un cartón por su serial."""

    serial: str
    exists: bool
    series_id: str = ""
    card_index: int = 0
    model: CardModel = CardModel.A
    sold: bool = False
    seller: str = ""
    sale_type: str = ""
    line_rows: tuple[int, ...] = ()
    bingo: bool = False
    card: BingoCard | None = None

    @property
    def has_prize(self) -> bool:
        return bool(self.line_rows) or self.bingo


class VerificationService:
    """Une cartón generado, serie, venta y resultado del juego."""

    def __init__(self, repository: SQLiteSeriesRepository, sales: SalesService | None = None) -> None:
        self.repository = repository
        self.sales = sales

    def verify(
        self,
        serial: str,
        called_numbers: set[int] | frozenset[int],
        expected_model: CardModel | str | None = None,
    ) -> VerificationRecord:
        serial = serial.strip()
        if not serial:
            raise ValueError("Debe indicar el número o serial del cartón")

        try:
            card = self.repository.get_card(serial)
            if not serial.isdigit() and serial != card.serial:
                raise KeyError(serial)
            series_id, card_index = self.repository.get_card_position(card.serial)
        except KeyError as exc:
            raise ValueError(f"El cartón '{serial}' no existe en las series generadas") from exc

        if expected_model is not None:
            try:
                expected = expected_model if isinstance(expected_model, CardModel) else CardModel(str(expected_model))
            except ValueError as exc:
                raise ValueError("El modelo de la partida no es válido") from exc
            if card.model is not expected:
                raise ValueError(
                    f"CARTÓN DE OTRO MODELO · PARTIDA: {expected.value} · CARTÓN: {card.model.value}"
                )

        check = CardCheckService.check(card, called_numbers)
        sold = False
        seller = ""
        sale_type = ""
        if self.sales is not None:
            sale = self.sales.find_card_sale(card.serial, series_id)
            if sale is not None:
                sold, seller, sale_type = True, sale.seller, sale.sale_type

        return VerificationRecord(
            serial=card.serial,
            exists=True,
            series_id=series_id,
            card_index=card_index,
            model=card.model,
            sold=sold,
            seller=seller,
            sale_type=sale_type,
            line_rows=check.line_rows,
            bingo=check.bingo,
            card=card,
        )
