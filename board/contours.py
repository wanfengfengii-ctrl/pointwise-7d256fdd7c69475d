from board.canvas import add_wall, load_walls, remove_wall
from board.gates import check_attached_gate, fulfill_gate, pending_gate_for_edge
from board.journal import append_contour
from board.view import capture_view
from lesson.board_spec import parse_edge
from lesson.lifecycle import require_open
from lesson.service import BusinessError, json_text, text, transaction
from lesson.session import get_session

normalize_edge = parse_edge


def initialize_contours(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS contour_requests (
            class_id TEXT NOT NULL REFERENCES sessions(class_id),
            operation_id TEXT NOT NULL,
            intent TEXT NOT NULL,
            PRIMARY KEY (class_id, operation_id)
        )
    ''')


def edit_contour(connection, class_id, operation_id, raw_edge, action, gate_id=None):
    operation_id = text(operation_id, 'operation_id')
    if action not in ('add', 'remove'):
        raise BusinessError(400, 'invalid_contour_action')
    with transaction(connection, write=True):
        session = get_session(connection, class_id)
        require_open(connection, class_id)
        edge = normalize_edge(raw_edge, session.spec)
        if gate_id is not None:
            gate_id = text(gate_id, 'gate_id')
            if action != 'remove':
                raise BusinessError(400, 'invalid_gate_action')
            check_attached_gate(connection, class_id, gate_id, edge)
        intent = json_text([action, edge] if gate_id is None else [action, edge, gate_id])
        prior = connection.execute('''
            SELECT intent FROM contour_requests WHERE class_id = ? AND operation_id = ?
        ''', (class_id, operation_id)).fetchone()
        if prior is not None:
            if prior['intent'] != intent:
                raise BusinessError(409, 'contour_conflict')
        else:
            gate = pending_gate_for_edge(connection, class_id, edge) if action == 'remove' else None
            walls_before = load_walls(connection, class_id) if gate is not None else None
            operation = add_wall if action == 'add' else remove_wall
            if operation(connection, class_id, edge):
                sequence = append_contour(connection, class_id, operation_id, edge, action)
                if gate is not None:
                    fulfill_gate(
                        connection, class_id, session.spec, gate, walls_before, operation_id, sequence,
                    )
            connection.execute('INSERT INTO contour_requests VALUES (?, ?, ?)', (class_id, operation_id, intent))
        view = capture_view(connection, class_id)
        return {'class_id': class_id, 'walls': sorted(view.walls), 'sequence': view.sequence}
