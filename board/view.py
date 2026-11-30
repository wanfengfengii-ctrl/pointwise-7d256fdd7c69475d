from dataclasses import dataclass

from board.canvas import load_walls, read_colors
from board.journal import current_sequence
from lesson.board_spec import Cell, Edge
from lesson.session import Session, get_session


@dataclass(frozen=True)
class BoardView:
    session: Session
    walls: frozenset[Edge]
    sequence: int

    def as_dict(self):
        return {**self.session.as_dict(), 'walls': sorted(self.walls), 'sequence': self.sequence}


@dataclass(frozen=True)
class FinalBoardView:
    session: Session
    colors: dict[Cell, str]
    sequence: int


def capture_view(connection, class_id):
    return BoardView(
        get_session(connection, class_id), load_walls(connection, class_id), current_sequence(connection, class_id),
    )


def capture_final_view(connection, class_id):
    return FinalBoardView(
        get_session(connection, class_id), read_colors(connection, class_id), current_sequence(connection, class_id),
    )
