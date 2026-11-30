from dataclasses import dataclass

from lesson.service import BusinessError, text


@dataclass(frozen=True)
class Palette:
    pigments: tuple[str, ...]

    def contains(self, pigment):
        return pigment in self.pigments


def parse_palette(value):
    if not isinstance(value, list) or not value:
        raise BusinessError(400, 'invalid_palette')
    pigments = tuple(text(pigment, 'palette') for pigment in value)
    if len(set(pigments)) != len(pigments):
        raise BusinessError(400, 'invalid_palette')
    return Palette(pigments)
