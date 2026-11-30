import json
from dataclasses import dataclass

from lesson.board_spec import BoardSpec, Edge, parse_board_spec, parse_edge
from lesson.palette import Palette, parse_palette
from lesson.service import BusinessError, json_text, stable_id


@dataclass(frozen=True)
class ProofView:
    view_id: str
    class_id: str
    spec: BoardSpec
    palette: Palette
    walls: frozenset[Edge]
    sequence: int

    def as_dict(self):
        return {
            'view_id': self.view_id, 'class_id': self.class_id,
            'rows': self.spec.rows, 'cols': self.spec.cols,
            'palette': self.palette.pigments, 'walls': sorted(self.walls),
            'sequence': self.sequence,
        }


def initialize_views(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS proof_views (
            view_id TEXT PRIMARY KEY,
            class_id TEXT NOT NULL,
            snapshot TEXT NOT NULL
        )
    ''')


def _parse_view(class_id, snapshot):
    if snapshot.get('class_id') != class_id:
        raise BusinessError(409, 'wrong_class')
    spec = parse_board_spec(snapshot.get('rows'), snapshot.get('cols'))
    palette = parse_palette(snapshot.get('palette'))
    sequence = snapshot.get('sequence')
    walls = snapshot.get('walls')
    if type(sequence) is not int or sequence < 0 or not isinstance(walls, list):
        raise BusinessError(400, 'invalid_view')
    edges = frozenset(parse_edge(edge, spec) for edge in walls)
    view_id = stable_id('view', [class_id, spec.rows, spec.cols, palette.pigments, sequence, sorted(edges)])
    return ProofView(view_id, class_id, spec, palette, edges, sequence)


def save_view(connection, class_id, snapshot):
    view = _parse_view(class_id, snapshot)
    connection.execute(
        'INSERT INTO proof_views VALUES (?, ?, ?) ON CONFLICT(view_id) DO NOTHING',
        (view.view_id, class_id, json_text(view.as_dict())),
    )
    return view


def resolve_view(connection, class_id, view_id):
    row = connection.execute('SELECT * FROM proof_views WHERE view_id = ?', (view_id,)).fetchone()
    if row is None:
        raise BusinessError(404, 'view_not_found')
    if row['class_id'] != class_id:
        raise BusinessError(409, 'wrong_class')
    return _parse_view(class_id, json.loads(row['snapshot']))
