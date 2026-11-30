from collections import deque

from lesson.board_spec import BoardSpec, Cell, Edge, parse_cell


def reachable_cells(spec: BoardSpec, walls: set[Edge] | frozenset[Edge], seed: Cell) -> tuple[Cell, ...]:
    seed = parse_cell(seed, spec)
    visited = {seed}
    frontier = deque([seed])
    while frontier:
        cell = frontier.popleft()
        for neighbor in spec.neighbors(cell):
            if neighbor in visited:
                continue
            edge = (cell, neighbor) if cell < neighbor else (neighbor, cell)
            if edge in walls:
                continue
            visited.add(neighbor)
            frontier.append(neighbor)
    return tuple(sorted(visited))
