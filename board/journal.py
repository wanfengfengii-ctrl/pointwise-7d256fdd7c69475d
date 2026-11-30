import json
from dataclasses import dataclass

from dispatch.payload import OrderPayload, decode_order, encode_order
from lesson.board_spec import Cell, parse_cell
from lesson.service import json_text, stable_id


@dataclass(frozen=True)
class FillEvent:
    class_id: str
    sequence: int
    order_id: str
    request_id: str
    preview_id: str
    pigment: str
    cells: tuple[Cell, ...]
    first_receipt: str

    def as_receipt(self):
        return {
            'status': 'applied', 'class_id': self.class_id, 'sequence': self.sequence,
            'order_id': self.order_id, 'request_id': self.request_id, 'preview_id': self.preview_id,
            'pigment': self.pigment, 'cells': self.cells, 'first_receipt': self.first_receipt,
        }


def initialize_journal(connection):
    connection.executescript('''
        CREATE TABLE IF NOT EXISTS board_events (
            class_id TEXT NOT NULL REFERENCES sessions(class_id),
            sequence INTEGER NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('contour', 'fill')),
            event_id TEXT NOT NULL,
            body TEXT NOT NULL,
            PRIMARY KEY (class_id, sequence),
            UNIQUE (class_id, kind, event_id)
        );
        CREATE TABLE IF NOT EXISTS delivery_identities (
            class_id TEXT NOT NULL REFERENCES sessions(class_id),
            request_id TEXT NOT NULL,
            order_id TEXT NOT NULL UNIQUE,
            payload TEXT NOT NULL,
            PRIMARY KEY (class_id, request_id)
        );
    ''')


def current_sequence(connection, class_id):
    return connection.execute(
        'SELECT coalesce(max(sequence), 0) FROM board_events WHERE class_id = ?', (class_id,),
    ).fetchone()[0]


def append_contour(connection, class_id, operation_id, edge, action):
    sequence = current_sequence(connection, class_id) + 1
    connection.execute(
        'INSERT INTO board_events VALUES (?, ?, ?, ?, ?)',
        (class_id, sequence, 'contour', operation_id, json_text({'edge': edge, 'action': action})),
    )
    return sequence


def append_fill(connection, order: OrderPayload, cells):
    sequence = current_sequence(connection, order.class_id) + 1
    event = FillEvent(
        order.class_id, sequence, order.order_id, order.request_id, order.preview_id, order.pigment,
        cells, stable_id('receipt', [order.order_id, sequence]),
    )
    connection.execute(
        'INSERT INTO board_events VALUES (?, ?, ?, ?, ?)',
        (order.class_id, sequence, 'fill', order.order_id, json_text(event.as_receipt())),
    )
    return event


def append_gate_fill(connection, gate, cells):
    sequence = current_sequence(connection, gate.class_id) + 1
    event = FillEvent(
        gate.class_id, sequence, gate.gate_id, gate.request_id, gate.view_id,
        gate.pigment, cells, stable_id('receipt', [gate.gate_id, sequence]),
    )
    connection.execute(
        'INSERT INTO board_events VALUES (?, ?, ?, ?, ?)',
        (gate.class_id, sequence, 'fill', gate.gate_id, json_text(event.as_receipt())),
    )
    return event


def bind_delivery_identity(connection, order: OrderPayload):
    connection.execute(
        'INSERT INTO delivery_identities VALUES (?, ?, ?, ?)',
        (order.class_id, order.request_id, order.order_id, json_text(encode_order(order))),
    )


def read_delivery_identity(connection, class_id, request_id):
    row = connection.execute('''
        SELECT payload FROM delivery_identities WHERE class_id = ? AND request_id = ?
    ''', (class_id, request_id)).fetchone()
    return None if row is None else decode_order(json.loads(row['payload']))


def _read_fill(body):
    receipt = json.loads(body)
    return FillEvent(
        receipt['class_id'], receipt['sequence'], receipt['order_id'], receipt['request_id'],
        receipt['preview_id'], receipt['pigment'], tuple(parse_cell(cell) for cell in receipt['cells']),
        receipt['first_receipt'],
    )


def read_first_receipt(connection, class_id, order_id):
    row = connection.execute('''
        SELECT body FROM board_events WHERE class_id = ? AND kind = 'fill' AND event_id = ?
    ''', (class_id, order_id)).fetchone()
    return None if row is None else _read_fill(row['body'])


def list_fills_through(connection, class_id, sequence):
    rows = connection.execute('''
        SELECT body FROM board_events
        WHERE class_id = ? AND kind = 'fill' AND sequence <= ? ORDER BY sequence
    ''', (class_id, sequence))
    return tuple(_read_fill(row['body']) for row in rows)
