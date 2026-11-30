from dataclasses import asdict, dataclass
from typing import Iterable

from board.journal import FillEvent
from lesson.board_spec import Cell


@dataclass(frozen=True)
class FillReference:
    sequence: int
    order_id: str
    request_id: str
    preview_id: str
    pigment: str
    cells: tuple[Cell, ...]
    first_receipt: str

    def as_dict(self):
        return asdict(self)


def build_fill_refs(events: Iterable[FillEvent]):
    return tuple(
        FillReference(
            event.sequence, event.order_id, event.request_id, event.preview_id,
            event.pigment, event.cells, event.first_receipt,
        )
        for event in events
    )
