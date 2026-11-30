from dataclasses import dataclass

from lesson.service import BusinessError

Cell = tuple[int, int]
Edge = tuple[Cell, Cell]


@dataclass(frozen=True)
class BoardSpec:
    rows: int
    cols: int

    def contains(self, cell: Cell) -> bool:
        row, col = cell
        return 0 <= row < self.rows and 0 <= col < self.cols

    def neighbors(self, cell: Cell):
        row, col = cell
        candidates = ((row - 1, col), (row, col - 1), (row, col + 1), (row + 1, col))
        for candidate in candidates:
            if self.contains(candidate):
                yield candidate


def parse_board_spec(rows, cols):
    if type(rows) is not int or type(cols) is not int or rows <= 0 or cols <= 0:
        raise BusinessError(400, 'invalid_board_spec')
    return BoardSpec(rows, cols)


def parse_cell(value, spec=None) -> Cell:
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise BusinessError(400, 'invalid_cell')
    row, col = value
    if type(row) is not int or type(col) is not int or row < 0 or col < 0:
        raise BusinessError(400, 'invalid_cell')
    cell = (row, col)
    if spec is not None and not spec.contains(cell):
        raise BusinessError(400, 'cell_out_of_bounds')
    return cell


def parse_edge(value, spec: BoardSpec) -> Edge:
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise BusinessError(400, 'invalid_edge')
    start, end = (parse_cell(item, spec) for item in value)
    if abs(start[0] - end[0]) + abs(start[1] - end[1]) != 1:
        raise BusinessError(400, 'invalid_edge')
    return (start, end) if start < end else (end, start)
