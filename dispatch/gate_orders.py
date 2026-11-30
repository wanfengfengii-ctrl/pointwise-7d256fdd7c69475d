import json

from dispatch.gate_payload import encode_gate, make_gate_payload
from lesson.board_spec import parse_cell, parse_edge
from lesson.service import BusinessError, json_text, text, transaction
from proof.region import reachable_cells
from proof.snapshot import resolve_view


def initialize_gate_orders(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS gate_orders (
            class_id TEXT PRIMARY KEY,
            request_id TEXT NOT NULL,
            payload TEXT NOT NULL
        )
    ''')


def issue_gate_order(connection, class_id, request_id, view_id, raw_edge, raw_seed, raw_pigment):
    request_id = text(request_id, 'request_id')
    view_id = text(view_id, 'view_id')
    with transaction(connection, write=True):
        view = resolve_view(connection, class_id, view_id)
        edge = parse_edge(raw_edge, view.spec)
        seed = parse_cell(raw_seed, view.spec)
        pigment = text(raw_pigment, 'pigment')
        if not view.palette.contains(pigment):
            raise BusinessError(400, 'invalid_pigment')
        if edge not in view.walls:
            raise BusinessError(400, 'gate_wall_not_in_view')
        before = reachable_cells(view.spec, view.walls, seed)
        after = reachable_cells(view.spec, view.walls - {edge}, seed)
        approved = tuple(sorted(set(after) - set(before)))
        if not approved:
            raise BusinessError(400, 'gate_region_unchanged')
        gate = make_gate_payload(view, request_id, edge, seed, pigment, approved)
        encoded = json_text(encode_gate(gate))
        row = connection.execute(
            'SELECT payload FROM gate_orders WHERE class_id = ?', (class_id,),
        ).fetchone()
        if row is not None:
            if row['payload'] != encoded:
                raise BusinessError(409, 'request_conflict')
            return json.loads(row['payload'])
        connection.execute(
            'INSERT INTO gate_orders VALUES (?, ?, ?)', (class_id, request_id, encoded),
        )
        return json.loads(encoded)
