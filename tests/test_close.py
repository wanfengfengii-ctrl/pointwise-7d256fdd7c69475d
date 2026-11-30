import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from lesson.service import database, post_json
from tests.support import Classroom, FAR_WALL, LEFT, colored, scenario


class CloseTests(unittest.TestCase):
    def setUp(self):
        self.room = self.enterContext(Classroom())

    def test_close_class_recolor_and_original_refs(self):
        room = self.room
        room.open()
        room.partition()
        first = room.apply(room.order('blue'))
        second = room.apply(room.order('red', pigment='红'))
        record = room.finish('done')
        self.assertEqual(record['sequence'], 4)
        self.assertEqual(record['colors'], colored(LEFT, '红'))
        self.assertEqual(record['coverage'], {
            'painted': 2, 'by_pigment': [{'pigment': '蓝', 'cells': 0}, {'pigment': '红', 'cells': 2}],
        })
        refs = [{key: value for key, value in receipt.items() if key not in ('status', 'class_id')}
                for receipt in (first, second)]
        self.assertEqual(record['fills'], refs)
        self.assertEqual(room.finish('done'), record)
        room.stop_teacher()
        room.stop_projector()
        room.start_projector()
        room.start_teacher()
        scenario(
            'close_class', {'passes': ['蓝', '红'], 'left_cells': LEFT},
            {'painted': 2, 'colors': colored(LEFT, '红'), 'sequences': [3, 4]},
            {'painted': record['coverage']['painted'], 'colors': record['colors'],
             'sequences': [fill['sequence'] for fill in record['fills']]},
            record, room.review('done'),
            ['board/view.py', 'close/finalize.py', 'close/coverage.py', 'close/provenance.py', 'close/review.py'],
            'The second pass replaces both blue cells. Both passes remain in the journal after two contours.',
        )

    def test_empty_closed_class_and_invalid_lookup(self):
        room = self.room
        room.open('Empty')
        room.open('Other')
        room.review('missing', 'Empty', status=404)
        room.finish('absent', 'Missing', status=404)
        record = room.finish('empty-finish', 'Empty')
        self.assertEqual(record['sequence'], 0)
        self.assertEqual(record['coverage'], {
            'painted': 0, 'by_pigment': [{'pigment': '蓝', 'cells': 0}, {'pigment': '红', 'cells': 0}],
        })
        self.assertEqual(record['fills'], [])
        self.assertEqual(record['colors'], [])
        self.assertEqual(room.review('empty-finish', 'Empty'), record)
        self.assertEqual(room.open('Empty')['phase'], 'closed')
        self.assertEqual(room.canvas('Empty')['sequence'], 0)
        room.finish('new-finish', 'Empty', status=409)
        room.finish('empty-finish', 'Other', status=409)
        self.assertEqual(room.canvas('Other')['phase'], 'open')
        room.review('empty-finish', 'Other', status=404)

    def test_finish_and_fill_both_commit_orders(self):
        room = self.room
        for fill_first in (True, False):
            with self.subTest(fill_first=fill_first):
                class_id = 'fill-first' if fill_first else 'finish-first'
                room.open(class_id)
                room.partition(class_id)
                original = room.order('blue', class_id)
                blue = room.apply(original)
                red = room.order('red', class_id, pigment='红')
                if fill_first:
                    self.assertEqual(room.apply(red)['sequence'], 4)
                record = room.finish(class_id, class_id)
                if not fill_first:
                    self.assertEqual(room.apply(red, status=409), {'error': 'class_closed'})
                    room.first_receipt(red, status=404)
                expected_pigment = '红' if fill_first else '蓝'
                expected_history = ['蓝', '红'] if fill_first else ['蓝']
                self.assertEqual(record['sequence'], 4 if fill_first else 3)
                self.assertEqual(record['colors'], colored(LEFT, expected_pigment))
                self.assertEqual([fill['pigment'] for fill in record['fills']], expected_history)
                self.assertEqual(room.apply(original), blue)
                self.assertEqual(room.contour('too-late', FAR_WALL, class_id=class_id, status=409),
                                 {'error': 'class_closed'})
                self.assertEqual(room.canvas(class_id)['sequence'], record['sequence'])
                self.assertEqual(room.review(class_id, class_id), record)

    def test_overlapping_finish_and_fill_share_one_cut(self):
        room = self.room
        room.open()
        room.partition()
        room.apply(room.order('blue'))
        red = room.order('red', pigment='红')
        port = room.projector.port
        gate = Barrier(2, timeout=5)

        def submit(path, body):
            gate.wait()
            return post_json(port, path, {'class_id': 'A', **body})

        with ThreadPoolExecutor(max_workers=2) as executor:
            finish = executor.submit(submit, '/finish', {'finish_id': 'overlap'})
            fill = executor.submit(submit, '/apply', {'order': red})
            finish_status, record = finish.result(timeout=20)
            fill_status, outcome = fill.result(timeout=20)
        self.assertEqual(finish_status, 200)
        if fill_status == 200:
            self.assertEqual(outcome['sequence'], 4)
            self.assertEqual(record['colors'], colored(LEFT, '红'))
            self.assertEqual([ref['sequence'] for ref in record['fills']], [3, 4])
        else:
            self.assertEqual((fill_status, outcome), (409, {'error': 'class_closed'}))
            self.assertEqual(record['colors'], colored(LEFT, '蓝'))
            self.assertEqual([ref['sequence'] for ref in record['fills']], [3])
        self.assertEqual(record['sequence'], record['fills'][-1]['sequence'])
        self.assertEqual(room.canvas()['colors'], record['colors'])
        self.assertEqual(room.canvas()['sequence'], record['sequence'])

    def test_failed_freeze_leaves_open_board_and_no_record(self):
        room = self.room
        room.open()
        room.partition()
        room.apply(room.order())
        before = room.canvas()
        with database(room.projector_db) as connection:
            connection.execute('''
                CREATE TRIGGER fail_close BEFORE UPDATE OF phase ON sessions
                WHEN NEW.phase = 'closed' BEGIN SELECT RAISE(ABORT, 'test close write failure'); END
            ''')
        self.assertEqual(room.finish('retry', status=500), {'error': 'storage_error'})
        self.assertEqual(room.review('retry', status=404), {'error': 'record_not_found'})
        self.assertEqual(room.canvas(), before)
        with database(room.projector_db) as connection:
            connection.execute('DROP TRIGGER fail_close')
        room.apply(room.order('red', pigment='红'))
        result = room.finish('retry')
        self.assertEqual(result['colors'], colored(LEFT, '红'))
        self.assertEqual(result['sequence'], 4)
        self.assertEqual(len(result['fills']), 2)
