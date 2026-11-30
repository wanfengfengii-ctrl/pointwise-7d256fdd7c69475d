import unittest

from tests.support import Classroom, scenario


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.room = self.enterContext(Classroom())
        self.room.open(rows=2, cols=2)

    def test_bad_edge(self):
        room = self.room
        before = room.canvas()
        edge = [[0, 0], [1, 1]]
        result = room.contour('diagonal', edge, status=400)
        scenario(
            'bad_edge', {'edge': edge, 'action': 'add'}, {'error': 'invalid_edge'}, result,
            before, room.canvas(), ['lesson/board_spec.py', 'board/contours.py', 'board/journal.py'],
            'The endpoints differ by one on both axes and do not share a side.',
        )

    def test_out_of_bounds_edge(self):
        room = self.room
        before = room.canvas()
        for edge in ([[0, 1], [0, 2]], [[-1, 0], [0, 0]], [[0, 0], [0, 0]]):
            with self.subTest(edge=edge):
                room.contour('bad-edge', edge, status=400)
                self.assertEqual(room.canvas(), before)

    def test_edge_order_and_contour_replay(self):
        room = self.room
        edge = [[0, 0], [0, 1]]
        added = room.contour('add', list(reversed(edge)))
        self.assertEqual((added['walls'], added['sequence']), ([edge], 1))
        self.assertEqual(room.contour('add', edge), added)
        self.assertEqual(room.contour('same-wall', edge), added)
        removed = room.contour('remove', edge, 'remove')
        self.assertEqual((removed['walls'], removed['sequence']), ([], 2))
        self.assertEqual(room.contour('add', edge), removed)
        self.assertEqual(room.contour('add', edge, 'remove', status=409), {'error': 'contour_conflict'})
        self.assertEqual(room.canvas()['sequence'], 2)
