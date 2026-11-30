import json

from dispatch.payload import OrderPayload
from lesson.service import json_text, stable_id, transaction


def initialize_receipt_links(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS receipt_links (
            order_id TEXT PRIMARY KEY REFERENCES orders(order_id),
            receipt TEXT NOT NULL
        )
    ''')


def read_receipt_link(connection, order_id):
    row = connection.execute('SELECT receipt FROM receipt_links WHERE order_id = ?', (order_id,)).fetchone()
    return None if row is None else json.loads(row['receipt'])


def reconcile_receipt(connection, order: OrderPayload, receipt):
    if not isinstance(receipt, dict):
        return None
    sequence = receipt.get('sequence')
    if type(sequence) is not int or sequence <= 0:
        return None
    expected = {
        'status': 'applied', 'class_id': order.class_id, 'order_id': order.order_id,
        'request_id': order.request_id, 'preview_id': order.preview_id,
        'pigment': order.pigment, 'cells': order.approved_cells, 'sequence': sequence,
        'first_receipt': stable_id('receipt', [order.order_id, sequence]),
    }
    try:
        encoded = json_text(receipt)
    except (ValueError, RecursionError):
        return None
    if encoded != json_text(expected):
        return None
    with transaction(connection, write=True):
        connection.execute('''
            INSERT INTO receipt_links VALUES (?, ?) ON CONFLICT(order_id) DO NOTHING
        ''', (order.order_id, encoded))
        return read_receipt_link(connection, order.order_id)
