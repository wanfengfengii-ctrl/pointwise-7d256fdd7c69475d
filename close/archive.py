import json
from dataclasses import dataclass

from board.canvas import colors_as_list
from close.coverage import CoverageTotals
from close.provenance import FillReference
from lesson.board_spec import Cell
from lesson.service import json_text


@dataclass(frozen=True)
class ClassRecord:
    class_id: str
    finish_id: str
    sequence: int
    colors: dict[Cell, str]
    coverage: CoverageTotals
    fills: tuple[FillReference, ...]

    def as_dict(self):
        return {
            'class_id': self.class_id, 'finish_id': self.finish_id, 'sequence': self.sequence,
            'colors': colors_as_list(self.colors), 'coverage': self.coverage.as_dict(),
            'fills': [fill.as_dict() for fill in self.fills],
        }


def initialize_archive(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS class_records (
            class_id TEXT PRIMARY KEY REFERENCES sessions(class_id),
            finish_id TEXT NOT NULL UNIQUE,
            record TEXT NOT NULL
        )
    ''')


def save_record(connection, record: ClassRecord):
    encoded = json_text(record.as_dict())
    connection.execute('INSERT INTO class_records VALUES (?, ?, ?)', (record.class_id, record.finish_id, encoded))
    return json.loads(encoded)


def get_record(connection, class_id, finish_id):
    row = connection.execute('''
        SELECT record FROM class_records WHERE class_id = ? AND finish_id = ?
    ''', (class_id, finish_id)).fetchone()
    return None if row is None else json.loads(row['record'])


def lookup_finish_owner(connection, finish_id):
    row = connection.execute('SELECT class_id FROM class_records WHERE finish_id = ?', (finish_id,)).fetchone()
    return None if row is None else row['class_id']
