from dataclasses import asdict, dataclass, fields

from lesson.board_spec import Cell, Edge, parse_cell, parse_edge
from lesson.service import BusinessError, stable_id, text


@dataclass(frozen=True)
class GatePayload:
    class_id: str
    request_id: str
    view_id: str
    edge: Edge
    seed: Cell
    pigment: str
    gate_id: str
    view_sequence: int
    approved_cells: tuple[Cell, ...]


def gate_identity(class_id, request_id):
    return stable_id('gate', [class_id, request_id])


def make_gate_payload(view, request_id, edge, seed, pigment, approved_cells):
    return GatePayload(
        view.class_id, request_id, view.view_id, edge, seed, pigment,
        gate_identity(view.class_id, request_id), view.sequence, approved_cells,
    )


def encode_gate(gate):
    return asdict(gate)


def decode_gate(body):
    if not isinstance(body, dict) or body.keys() != {field.name for field in fields(GatePayload)}:
        raise BusinessError(400, 'invalid_gate')
    class_id = text(body['class_id'], 'class_id')
    request_id = text(body['request_id'], 'request_id')
    gate_id = text(body['gate_id'], 'gate_id')
    if gate_id != gate_identity(class_id, request_id):
        raise BusinessError(409, 'gate_identity_conflict')
    view_sequence = body['view_sequence']
    if type(view_sequence) is not int or view_sequence < 0:
        raise BusinessError(400, 'invalid_gate')
    edge = parse_edge(body['edge'], None)
    seed = parse_cell(body['seed'])
    cells = body['approved_cells']
    if not isinstance(cells, (tuple, list)) or not cells:
        raise BusinessError(400, 'invalid_gate')
    approved = tuple(parse_cell(cell) for cell in cells)
    if tuple(sorted(set(approved))) != approved:
        raise BusinessError(400, 'invalid_approved_cells')
    return GatePayload(
        class_id, request_id, text(body['view_id'], 'view_id'), edge, seed,
        text(body['pigment'], 'pigment'), gate_id, view_sequence, approved,
    )
