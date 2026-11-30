from collections import Counter
from dataclasses import dataclass

from lesson.board_spec import Cell
from lesson.palette import Palette


@dataclass(frozen=True)
class CoverageTotals:
    painted: int
    counts: tuple[tuple[str, int], ...]

    def as_dict(self):
        return {
            'painted': self.painted,
            'by_pigment': [{'pigment': pigment, 'cells': count} for pigment, count in self.counts],
        }


def count_final_colors(palette: Palette, colors: dict[Cell, str | None]):
    counts = Counter(pigment for pigment in colors.values() if pigment is not None)
    return CoverageTotals(sum(counts.values()), tuple((pigment, counts[pigment]) for pigment in palette.pigments))
