import json
from dataclasses import dataclass

from lesson.board_spec import BoardSpec, parse_board_spec
from lesson.lifecycle import SessionPhase
from lesson.palette import Palette, parse_palette
from lesson.service import BusinessError, json_text, text, transaction


@dataclass(frozen=True)
class Session:
    class_id: str
    spec: BoardSpec
    palette: Palette
    phase: SessionPhase

    def as_dict(self):
        return {
            'class_id': self.class_id,
            'rows': self.spec.rows,
            'cols': self.spec.cols,
            'palette': self.palette.pigments,
            'phase': self.phase.value,
        }


def initialize_sessions(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS sessions (
            class_id TEXT PRIMARY KEY,
            dimensions TEXT NOT NULL,
            palette TEXT NOT NULL,
            phase TEXT NOT NULL CHECK (phase IN ('open', 'closed'))
        )
    ''')


def _read_session(connection, class_id):
    row = connection.execute('SELECT * FROM sessions WHERE class_id = ?', (class_id,)).fetchone()
    if row is None:
        return None
    return Session(
        class_id,
        parse_board_spec(*json.loads(row['dimensions'])),
        parse_palette(json.loads(row['palette'])),
        SessionPhase(row['phase']),
    )


def get_session(connection, class_id):
    session = _read_session(connection, class_id)
    if session is None:
        raise BusinessError(404, 'class_not_found')
    return session


def open_class(connection, class_id, rows, cols, palette):
    class_id = text(class_id, 'class_id')
    spec = parse_board_spec(rows, cols)
    pigments = parse_palette(palette)
    with transaction(connection, write=True):
        existing = _read_session(connection, class_id)
        if existing is not None:
            if existing.spec != spec or existing.palette != pigments:
                raise BusinessError(409, 'class_spec_conflict')
            return existing
        session = Session(class_id, spec, pigments, SessionPhase.OPEN)
        connection.execute(
            'INSERT INTO sessions VALUES (?, ?, ?, ?)',
            (class_id, json_text([rows, cols]), json_text(pigments.pigments), session.phase.value),
        )
        return session
