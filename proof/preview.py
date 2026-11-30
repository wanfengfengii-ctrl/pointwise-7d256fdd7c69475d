from lesson.board_spec import parse_cell
from lesson.service import BusinessError, text
from proof.catalog import save_preview
from proof.region import reachable_cells
from proof.snapshot import resolve_view


def create_preview(connection, class_id, view_id, seed, pigment):
    view = resolve_view(connection, class_id, view_id)
    seed = parse_cell(seed, view.spec)
    pigment = text(pigment, 'pigment')
    if not view.palette.contains(pigment):
        raise BusinessError(400, 'invalid_pigment')
    cells = reachable_cells(view.spec, view.walls, seed)
    return save_preview(connection, view, seed, pigment, cells)
