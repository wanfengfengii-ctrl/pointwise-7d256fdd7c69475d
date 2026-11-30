import json

from lesson.board_spec import Cell, Edge, parse_cell
from lesson.service import json_text


def initialize_canvas(connection):
    connection.executescript('''
        CREATE TABLE IF NOT EXISTS walls (
            class_id TEXT NOT NULL REFERENCES sessions(class_id),
            edge TEXT NOT NULL,
            PRIMARY KEY (class_id, edge)
        );
        CREATE TABLE IF NOT EXISTS cell_colors (
            class_id TEXT NOT NULL REFERENCES sessions(class_id),
            cell TEXT NOT NULL,
            pigment TEXT NOT NULL,
            PRIMARY KEY (class_id, cell)
        );
    ''')


def load_walls(connection, class_id) -> frozenset[Edge]:
    rows = connection.execute('SELECT edge FROM walls WHERE class_id = ?', (class_id,))
    walls = set()
    for row in rows:
        a, b = json.loads(row['edge'])
        walls.add((parse_cell(a), parse_cell(b)))
    return frozenset(walls)


def add_wall(connection, class_id, edge):
    result = connection.execute(
        'INSERT INTO walls VALUES (?, ?) ON CONFLICT(class_id, edge) DO NOTHING',
        (class_id, json_text(edge)),
    )
    return result.rowcount == 1


def remove_wall(connection, class_id, edge):
    result = connection.execute('DELETE FROM walls WHERE class_id = ? AND edge = ?', (class_id, json_text(edge)))
    return result.rowcount == 1


def paint_cells(connection, class_id, cells, pigment):
    connection.executemany('''
        INSERT INTO cell_colors VALUES (?, ?, ?)
        ON CONFLICT(class_id, cell) DO UPDATE SET pigment = excluded.pigment
    ''', ((class_id, json_text(cell), pigment) for cell in cells))


def read_colors(connection, class_id) -> dict[Cell, str]:
    rows = connection.execute('SELECT cell, pigment FROM cell_colors WHERE class_id = ?', (class_id,))
    return {parse_cell(json.loads(row['cell'])): row['pigment'] for row in rows}


def colors_as_list(colors):
    return [{'cell': cell, 'pigment': colors[cell]} for cell in sorted(colors)]
