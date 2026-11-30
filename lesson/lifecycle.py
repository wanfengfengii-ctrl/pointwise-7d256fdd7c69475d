from enum import Enum

from lesson.service import BusinessError


class SessionPhase(str, Enum):
    OPEN = 'open'
    CLOSED = 'closed'


def read_phase(connection, class_id):
    row = connection.execute('SELECT phase FROM sessions WHERE class_id = ?', (class_id,)).fetchone()
    if row is None:
        raise BusinessError(404, 'class_not_found')
    return SessionPhase(row['phase'])


def require_open(connection, class_id):
    if read_phase(connection, class_id) is not SessionPhase.OPEN:
        raise BusinessError(409, 'class_closed')


def mark_closed(connection, class_id):
    cursor = connection.execute(
        'UPDATE sessions SET phase = ? WHERE class_id = ? AND phase = ?',
        (SessionPhase.CLOSED.value, class_id, SessionPhase.OPEN.value),
    )
    if cursor.rowcount != 1:
        require_open(connection, class_id)
        raise RuntimeError('session close did not update its row')
