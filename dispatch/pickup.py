from dispatch.orders import find_order
from dispatch.payload import encode_order
from lesson.service import transaction


def initialize_pickups(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS pickups (
            order_id TEXT PRIMARY KEY REFERENCES orders(order_id),
            pickup_id TEXT NOT NULL UNIQUE
        )
    ''')


def read_pickup(connection, order_id):
    row = connection.execute('SELECT pickup_id FROM pickups WHERE order_id = ?', (order_id,)).fetchone()
    return None if row is None else row['pickup_id']


def pickup_order(connection, class_id, order_id):
    with transaction(connection, write=True):
        order = find_order(connection, class_id, order_id)
        pickup_id = read_pickup(connection, order_id)
        if pickup_id is None:
            pickup_id = order.pickup_id
            connection.execute('INSERT INTO pickups VALUES (?, ?)', (order_id, pickup_id))
        return {'pickup_id': pickup_id, 'order': encode_order(order)}
