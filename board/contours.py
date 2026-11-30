from board.canvas import add_wall, remove_wall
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


def edit_contour(connection, class_id, operation_id, raw_edge, action):
    operation_id = text(operation_id, 'operation_id')
    if action not in ('add', 'remove'):
        raise BusinessError(400, 'invalid_contour_action')
    with transaction(connection, write=True):
        session = get_session(connection, class_id)
        require_open(connection, class_id)
        edge = normalize_edge(raw_edge, session.spec)
        intent = json_text([action, edge])
        prior = connection.execute('''
            SELECT intent FROM contour_requests WHERE class_id = ? AND operation_id = ?
        ''', (class_id, operation_id)).fetchone()
        if prior is not None:
            if prior['intent'] != intent:
                raise BusinessError(409, 'contour_conflict')
        else:
            operation = add_wall if action == 'add' else remove_wall
            if operation(connection, class_id, edge):
                append_contour(connection, class_id, operation_id, edge, action)
            connection.execute('INSERT INTO contour_requests VALUES (?, ?, ?)', (class_id, operation_id, intent))
        view = capture_view(connection, class_id)
        return {'class_id': class_id, 'walls': sorted(view.walls), 'sequence': view.sequence}
