import json

from board.canvas import load_walls, paint_cells
from board.journal import append_gate_fill
from dispatch.gate_payload import decode_gate, encode_gate
from lesson.board_spec import parse_edge
from lesson.lifecycle import require_open
from lesson.service import BusinessError, json_text, text, transaction
from lesson.session import get_session
from proof.region import reachable_cells

# 全服务统一口径：on_present（投影收妥绑定）。出示被投影收妥即完成绑定，
# 之后第一次实际拆墙无论是否附单都兑现门单；见 DELIVERY.md。


def initialize_gates(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS presented_gates (
            class_id TEXT PRIMARY KEY REFERENCES sessions(class_id),
            gate_id TEXT NOT NULL UNIQUE,
            payload TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('pending', 'applied', 'missed')),
            operation_id TEXT,
            sequence INTEGER,
            reason TEXT,
            first_receipt TEXT
        )
    ''')


def _row_for_class(connection, class_id):
    return connection.execute(
        'SELECT * FROM presented_gates WHERE class_id = ?', (class_id,),
    ).fetchone()


def _row_for_gate(connection, gate_id):
    return connection.execute(
        'SELECT * FROM presented_gates WHERE gate_id = ?', (gate_id,),
    ).fetchone()


def _result(row):
    gate = json.loads(row['payload'])
    result = {'status': row['status'], 'gate': gate}
    if row['status'] == 'pending':
        return result
    result['operation_id'] = row['operation_id']
    result['sequence'] = row['sequence']
    if row['status'] == 'applied':
        result['cells'] = gate['approved_cells']
        result['pigment'] = gate['pigment']
        result['first_receipt'] = row['first_receipt']
    else:
        result['reason'] = row['reason']
    return result


def _check_session(gate, session):
    if not session.palette.contains(gate.pigment):
        raise BusinessError(400, 'invalid_pigment')
    cells = (gate.seed, *gate.approved_cells, *gate.edge)
    if any(not session.spec.contains(cell) for cell in cells):
        raise BusinessError(400, 'cell_out_of_bounds')


def _first_removal(connection, class_id, edge, view_sequence):
    rows = connection.execute('''
        SELECT event_id, sequence, body FROM board_events
        WHERE class_id = ? AND kind = 'contour' AND sequence > ? ORDER BY sequence
    ''', (class_id, view_sequence))
    for row in rows:
        body = json.loads(row['body'])
        if body['action'] == 'remove' and parse_edge(body['edge'], None) == edge:
            return row['event_id'], row['sequence']
    return None


def present_gate(connection, class_id, raw_gate):
    gate = decode_gate(raw_gate)
    if gate.class_id != class_id:
        raise BusinessError(409, 'wrong_class')
    with transaction(connection, write=True):
        session = get_session(connection, class_id)
        row = _row_for_class(connection, class_id)
        if row is not None:
            if row['payload'] != json_text(encode_gate(gate)):
                raise BusinessError(409, 'gate_conflict')
            if row['status'] == 'pending':
                require_open(connection, class_id)
            return _result(row)
        require_open(connection, class_id)
        _check_session(gate, session)
        removal = _first_removal(connection, class_id, gate.edge, gate.view_sequence)
        if removal is None:
            connection.execute(
                'INSERT INTO presented_gates VALUES (?, ?, ?, ?, NULL, NULL, NULL, NULL)',
                (class_id, gate.gate_id, json_text(encode_gate(gate)), 'pending'),
            )
        else:
            operation_id, sequence = removal
            connection.execute(
                'INSERT INTO presented_gates VALUES (?, ?, ?, ?, ?, ?, ?, NULL)',
                (class_id, gate.gate_id, json_text(encode_gate(gate)),
                 'missed', operation_id, sequence, 'unbound'),
            )
        return _result(_row_for_class(connection, class_id))


def gate_receipt(connection, class_id, gate_id):
    gate_id = text(gate_id, 'gate_id')
    with transaction(connection):
        row = _row_for_gate(connection, gate_id)
        if row is None:
            raise BusinessError(404, 'gate_not_found')
        if row['class_id'] != class_id:
            raise BusinessError(409, 'wrong_class')
        if row['status'] == 'pending':
            require_open(connection, class_id)
        return _result(row)


def check_attached_gate(connection, class_id, gate_id, edge):
    row = _row_for_gate(connection, gate_id)
    if row is None:
        raise BusinessError(404, 'gate_not_found')
    if row['class_id'] != class_id:
        raise BusinessError(409, 'wrong_class')
    if decode_gate(json.loads(row['payload'])).edge != edge:
        raise BusinessError(409, 'gate_edge_mismatch')


def pending_gate_for_edge(connection, class_id, edge):
    row = _row_for_class(connection, class_id)
    if row is None or row['status'] != 'pending':
        return None
    gate = decode_gate(json.loads(row['payload']))
    return gate if gate.edge == edge else None


def fulfill_gate(connection, class_id, spec, gate, walls_before, operation_id, sequence):
    region_before = reachable_cells(spec, walls_before, gate.seed)
    region_after = reachable_cells(spec, walls_before - {gate.edge}, gate.seed)
    new_cells = tuple(sorted(set(region_after) - set(region_before)))
    if new_cells == gate.approved_cells:
        paint_cells(connection, class_id, new_cells, gate.pigment)
        event = append_gate_fill(connection, gate, new_cells)
        status, reason, first_receipt = 'applied', None, event.first_receipt
    else:
        status, reason, first_receipt = 'missed', 'region_changed', None
    connection.execute('''
        UPDATE presented_gates
        SET status = ?, operation_id = ?, sequence = ?, reason = ?, first_receipt = ?
        WHERE class_id = ?
    ''', (status, operation_id, sequence, reason, first_receipt, class_id))
