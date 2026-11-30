import json

from dispatch.payload import decode_order, encode_order, make_order_payload
from lesson.service import BusinessError, json_text, transaction
from proof.catalog import get_preview


def initialize_orders(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            order_id TEXT PRIMARY KEY,
            class_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            payload TEXT NOT NULL,
            UNIQUE (class_id, request_id)
        )
    ''')


def _by_request(connection, class_id, request_id):
    return connection.execute(
        'SELECT payload FROM orders WHERE class_id = ? AND request_id = ?', (class_id, request_id),
    ).fetchone()


def issue_order(connection, class_id, preview_id, request_id):
    with transaction(connection, write=True):
        row = _by_request(connection, class_id, request_id)
        if row is not None:
            original = decode_order(json.loads(row['payload']))
            if original.preview_id != preview_id:
                raise BusinessError(409, 'request_conflict')
            return original
        preview = get_preview(connection, class_id, preview_id)
        order = make_order_payload(preview, request_id)
        connection.execute(
            'INSERT INTO orders VALUES (?, ?, ?, ?)',
            (order.order_id, class_id, request_id, json_text(encode_order(order))),
        )
        return order


def find_order(connection, class_id, order_id):
    row = connection.execute(
        'SELECT payload FROM orders WHERE class_id = ? AND order_id = ?', (class_id, order_id),
    ).fetchone()
    if row is None:
        raise BusinessError(404, 'order_not_found')
    return decode_order(json.loads(row['payload']))


def find_order_by_request(connection, class_id, request_id):
    row = _by_request(connection, class_id, request_id)
    if row is None:
        raise BusinessError(404, 'order_not_found')
    return decode_order(json.loads(row['payload']))
