import unittest

from lesson.service import database
from tests.support import Classroom, LEFT, PARTITION, scenario


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.room = self.enterContext(Classroom())

    def test_preview_ok(self):
        room = self.room
        room.open()
        room.partition()
        preview = room.preview()
        board = room.canvas()
        scenario(
            'preview_ok', {'size': [2, 3], 'walls': PARTITION, 'seed': [0, 0], 'pigment': '蓝'},
            LEFT, preview['cells'], {'sequence': 2, 'colors': []},
            {'sequence': board['sequence'], 'colors': board['colors']},
            ['board/view.py', 'proof/snapshot.py', 'proof/preview.py', 'proof/region.py'],
            'The two blocked horizontal crossings leave the two cells of column zero connected vertically.',
        )

    def test_invalid_spec_creates_no_class(self):
        room = self.room
        for rows, cols, palette in ((0, 2, ['蓝']), (True, 2, ['蓝']), (2, 1.5, ['蓝']),
                                    (2, 2, []), (2, 2, ['蓝', '蓝']), (2, 2, [' '])):
            with self.subTest(rows=rows, cols=cols, palette=palette):
                room.at_teacher('/open', rows=rows, cols=cols, palette=palette, status=400)
                room.at_projector('/canvas', status=404)
        self.assertEqual(room.open()['phase'], 'open')

    def test_open_replay_keeps_existing_board(self):
        room = self.room
        original = room.open()
        room.partition()
        room.apply(room.order())
        before = room.canvas()
        self.assertEqual(room.open(), original)
        self.assertEqual(room.at_teacher('/open', rows=2, cols=3, palette=['红', '蓝'], status=409),
                         {'error': 'class_spec_conflict'})
        self.assertEqual(room.at_teacher('/open', rows=3, cols=3, palette=['蓝', '红'], status=409),
                         {'error': 'class_spec_conflict'})
        self.assertEqual(room.canvas(), before)

    def test_fixed_view_and_preview_survive_teacher_restart(self):
        room = self.room
        room.open()
        room.partition()
        old_view = room.at_teacher('/view')
        old_proof = room.preview(view_id=old_view['view_id'])
        room.contour('gap', PARTITION[0], 'remove')
        room.stop_teacher()
        room.start_teacher()
        self.assertEqual(room.at_teacher('/preview/get', preview_id=old_proof['preview_id']), old_proof)
        self.assertEqual(room.preview(view_id=old_view['view_id']), old_proof)
        self.assertEqual(old_proof['cells'], LEFT)
        new_proof = room.preview()
        self.assertNotEqual(new_proof['view_id'], old_view['view_id'])
        self.assertEqual(new_proof['cells'], [[0, 0], [0, 1], [0, 2], [1, 0], [1, 1], [1, 2]])
        self.assertEqual(room.pickup(room.issue(old_proof, 'old'))['order']['approved_cells'], LEFT)

    def test_four_neighbors_allow_detour_and_sort_row_major(self):
        room = self.room
        room.open(rows=2, cols=2)
        room.contour('top', [[0, 0], [0, 1]])
        self.assertEqual(room.preview(seed=[1, 1])['cells'], [[0, 0], [0, 1], [1, 0], [1, 1]])
        room.contour('left', [[0, 0], [1, 0]])
        self.assertEqual(room.preview()['cells'], [[0, 0]])
        self.assertEqual(room.preview(seed=[0, 1])['cells'], [[0, 1], [1, 0], [1, 1]])

    def test_invalid_preview_inputs_leave_catalog_empty(self):
        room = self.room
        room.open()
        room.open('B')
        view = room.at_teacher('/view')['view_id']
        for seed, pigment in (([2, 0], '蓝'), ([-1, 0], '蓝'), ([0.0, 0], '蓝'),
                              ([False, 0], '蓝'), ([0, 0], '绿'), ([0, 0], None)):
            with self.subTest(seed=seed, pigment=pigment):
                room.at_teacher('/preview', view_id=view, seed=seed, pigment=pigment, status=400)
        room.at_teacher('/preview', view_id='unknown', seed=[0, 0], pigment='蓝', status=404)
        room.at_teacher('/preview', 'B', view_id=view, seed=[0, 0], pigment='蓝', status=409)
        with database(room.teacher_db) as connection:
            self.assertEqual(connection.execute('SELECT count(*) FROM previews').fetchone()[0], 0)
        self.assertEqual(room.canvas()['colors'], [])
