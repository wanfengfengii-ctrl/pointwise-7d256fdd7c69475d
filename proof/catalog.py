import json
from dataclasses import asdict, dataclass

from lesson.board_spec import Cell, parse_cell
from lesson.service import BusinessError, json_text, stable_id
from proof.snapshot import ProofView


@dataclass(frozen=True)
class StoredPreview:
    preview_id: str
    class_id: str
    view_id: str
    view_sequence: int
    seed: Cell
    pigment: str
    cells: tuple[Cell, ...]

    def as_dict(self):
        return asdict(self)


def initialize_previews(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS previews (
            preview_id TEXT PRIMARY KEY,
            class_id TEXT NOT NULL,
            view_id TEXT NOT NULL REFERENCES proof_views(view_id),
            view_sequence INTEGER NOT NULL,
            seed TEXT NOT NULL,
            pigment TEXT NOT NULL,
            cells TEXT NOT NULL
        )
    ''')


def save_preview(connection, view: ProofView, seed, pigment, cells):
    preview_id = stable_id('preview', [view.view_id, seed, pigment])
    connection.execute('''
        INSERT INTO previews VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(preview_id) DO NOTHING
    ''', (preview_id, view.class_id, view.view_id, view.sequence, json_text(seed), pigment, json_text(cells)))
    return get_preview(connection, view.class_id, preview_id)


def get_preview(connection, class_id, preview_id):
    row = connection.execute('SELECT * FROM previews WHERE preview_id = ?', (preview_id,)).fetchone()
    if row is None:
        raise BusinessError(404, 'preview_not_found')
    if row['class_id'] != class_id:
        raise BusinessError(409, 'wrong_class')
    return StoredPreview(
        preview_id, class_id, row['view_id'], row['view_sequence'],
        parse_cell(json.loads(row['seed'])), row['pigment'],
        tuple(parse_cell(cell) for cell in json.loads(row['cells'])),
    )
