from board.canvas import load_walls, paint_cells
from board.journal import (
    append_fill, bind_delivery_identity, current_sequence, read_delivery_identity, read_first_receipt,
)
from dispatch.payload import decode_order, same_order_intent
from lesson.lifecycle import require_open
from lesson.service import BusinessError, transaction
from lesson.session import get_session
from proof.region import reachable_cells


def apply_order(connection, class_id, payload):
    order = decode_order(payload)
    if order.class_id != class_id:
        raise BusinessError(409, 'wrong_class')
    with transaction(connection, write=True):
        session = get_session(connection, class_id)
        prior = read_delivery_identity(connection, class_id, order.request_id)
        if prior is not None:
            if not same_order_intent(prior, order):
                raise BusinessError(409, 'request_conflict')
            receipt = read_first_receipt(connection, class_id, order.order_id)
            if receipt is not None:
                return receipt.as_receipt()
        require_open(connection, class_id)
        if not session.palette.contains(order.pigment):
            raise BusinessError(400, 'invalid_pigment')
        if any(not session.spec.contains(cell) for cell in order.approved_cells):
            raise BusinessError(400, 'cell_out_of_bounds')
        if prior is None:
            bind_delivery_identity(connection, order)
        actual_cells = reachable_cells(session.spec, load_walls(connection, class_id), order.seed)
        if actual_cells != order.approved_cells:
            return {
                'status': 'reproof', 'class_id': class_id, 'request_id': order.request_id,
                'sequence': current_sequence(connection, class_id),
            }
        paint_cells(connection, class_id, actual_cells, order.pigment)
        return append_fill(connection, order, actual_cells).as_receipt()
