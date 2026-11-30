from dataclasses import asdict, dataclass, fields

from lesson.board_spec import Cell, parse_cell
from lesson.service import BusinessError, stable_id, text


@dataclass(frozen=True)
class OrderPayload:
    class_id: str
    order_id: str
    request_id: str
    preview_id: str
    view_id: str
    view_sequence: int
    seed: Cell
    pigment: str
    approved_cells: tuple[Cell, ...]

    @property
    def pickup_id(self):
        return stable_id('pickup', self.order_id)


def make_order_payload(preview, request_id):
    return OrderPayload(
        preview.class_id, stable_id('order', [preview.class_id, request_id]), request_id,
        preview.preview_id, preview.view_id, preview.view_sequence,
        preview.seed, preview.pigment, preview.cells,
    )


def encode_order(order):
    return asdict(order)


def decode_order(body):
    if not isinstance(body, dict) or body.keys() != {field.name for field in fields(OrderPayload)}:
        raise BusinessError(400, 'invalid_order')
    class_id = text(body['class_id'], 'class_id')
    order_id = text(body['order_id'], 'order_id')
    request_id = text(body['request_id'], 'request_id')
    if order_id != stable_id('order', [class_id, request_id]):
        raise BusinessError(409, 'order_identity_conflict')
    view_sequence = body['view_sequence']
    if type(view_sequence) is not int or view_sequence < 0 or not isinstance(body['approved_cells'], (tuple, list)):
        raise BusinessError(400, 'invalid_order')
    seed = parse_cell(body['seed'])
    cells = tuple(parse_cell(cell) for cell in body['approved_cells'])
    if seed not in cells or tuple(sorted(set(cells))) != cells:
        raise BusinessError(400, 'invalid_approved_cells')
    return OrderPayload(
        class_id, order_id, request_id, text(body['preview_id'], 'preview_id'),
        text(body['view_id'], 'view_id'), view_sequence, seed, text(body['pigment'], 'pigment'), cells,
    )


def same_order_intent(left, right):
    return left == right
