import unittest

from lesson.service import TransportError, post_json
from tests.support import Classroom, FAR_WALL, LEFT, PARTITION, colored, scenario


class FillTests(unittest.TestCase):
    def setUp(self):
        self.room = self.enterContext(Classroom())

    def test_plain_fill(self):
        room = self.room
        room.open()
        room.partition()
        order = room.order()
        self.assertEqual(room.receipt(order), {'status': 'unverified'})
        actual = room.apply(order)
        self.assertEqual(actual['sequence'], 3)
        self.assertEqual(actual['order_id'], order['order_id'])
        self.assertTrue(actual['first_receipt'])
        self.assertEqual(room.first_receipt(order), actual)
        self.assertEqual(room.receipt(order), {'status': 'verified', 'receipt': actual})
        scenario(
            'plain_fill', {'seed': [0, 0], 'walls': PARTITION, 'pigment': '蓝'},
            {'status': 'applied', 'cells': LEFT}, {'status': actual['status'], 'cells': actual['cells']},
            {'colors': colored(LEFT, '蓝'), 'sequence': 3},
            {key: room.canvas()[key] for key in ('colors', 'sequence')},
            ['dispatch/pickup.py', 'board/fills.py', 'board/canvas.py', 'board/journal.py', 'dispatch/receipts.py'],
            'The left column is isolated and the two initial contour commits precede one fill.',
        )

    def test_opened_region_has_no_successful_paint(self):
        room = self.room
        room.open()
        room.partition()
        order = room.order()
        room.contour('opening', PARTITION[0], 'remove')
        before = room.canvas()
        result = room.apply(order, status=409)
        board = room.canvas()
        first_receipt = room.first_receipt(order, status=404)
        scenario(
            'opened_region', {'approved': LEFT, 'removed_wall': PARTITION[0]}, 'reproof', result['status'],
            {'colors': [], 'paint_delta': 0, 'receipt': 'unverified', 'first_receipt': 'receipt_not_found'},
            {'colors': board['colors'], 'paint_delta': board['sequence'] - before['sequence'],
             'receipt': room.receipt(order)['status'], 'first_receipt': first_receipt['error']},
            ['board/contours.py', 'proof/region.py', 'board/fills.py', 'board/journal.py', 'dispatch/status.py'],
            'A path now crosses the top row into the four right cells, so the empty picture is preserved.',
        )
        self.assertEqual(room.finish('opened')['fills'], [])

    def test_equal_size_different_cells_reproof(self):
        room = self.room
        room.open(rows=1, cols=3)
        left, seed, right = [0, 0], [0, 1], [0, 2]
        room.contour('right-wall', [seed, right])
        order = room.order(seed=seed)
        self.assertEqual(order['approved_cells'], [left, seed])
        room.contour('left-wall', [left, seed])
        room.contour('open-right', [seed, right], 'remove')
        self.assertEqual(room.preview(seed=seed)['cells'], [seed, right])
        result = room.apply(order, status=409)
        board = room.canvas()
        room.first_receipt(order, status=404)
        scenario(
            'opened_region.equal_size', {'approved': [left, seed], 'current': [seed, right]},
            'reproof', result['status'], {'sequence': 3, 'colors': [], 'status': 'unverified'},
            {'sequence': board['sequence'], 'colors': board['colors'], 'status': room.receipt(order)['status']},
            ['proof/region.py', 'dispatch/payload.py', 'board/fills.py', 'dispatch/status.py'],
            'On a three-cell row each single wall leaves a distinct pair connected to the center.',
        )

    def test_far_edit_with_teacher_disconnected(self):
        room = self.room
        room.open()
        room.partition()
        order = room.order()
        teacher_port = room.teacher.port
        room.stop_teacher()
        with self.assertRaises(TransportError):
            post_json(teacher_port, '/receipt', {'class_id': 'A', 'request_id': 'fill'})
        contour = room.contour('far', FAR_WALL)
        self.assertIn(FAR_WALL, contour['walls'])
        self.assertEqual(contour['sequence'], 3)
        result = room.apply(order)
        room.start_teacher()
        self.assertEqual(room.receipt(order), {'status': 'verified', 'receipt': result})
        self.assertEqual(room.first_receipt(order), result)
        board = room.canvas()
        scenario(
            'far_edit', {'approved': LEFT, 'added_wall': FAR_WALL, 'teacher_disconnected': True},
            {'status': 'applied', 'cells': LEFT}, {'status': result['status'], 'cells': result['cells']},
            {'colors': colored(LEFT, '蓝'), 'sequence': 4},
            {'colors': board['colors'], 'sequence': board['sequence']},
            ['dispatch/pickup.py', 'board/contours.py', 'board/fills.py', 'board/journal.py'],
            'The new wall lies wholly outside the left column, so the two approved cells still form the region.',
        )

    def test_wall_restored_before_first_delivery(self):
        room = self.room
        room.open()
        room.partition()
        order = room.order()
        room.contour('open', PARTITION[0], 'remove')
        room.contour('restore', PARTITION[0])
        result = room.apply(order)
        self.assertEqual(result['cells'], LEFT)
        self.assertEqual(result['sequence'], 5)
        self.assertEqual(room.canvas()['colors'], colored(LEFT, '蓝'))
        self.assertEqual(room.first_receipt(order), result)

    def test_reproof_keeps_identity_and_can_be_retried_after_restoration(self):
        room = self.room
        room.open()
        room.partition()
        order = room.order()
        room.contour('open', PARTITION[0], 'remove')
        self.assertEqual(room.apply(order, status=409)['status'], 'reproof')
        self.assertEqual(room.apply({**order, 'pigment': '红'}, status=409), {'error': 'request_conflict'})
        room.contour('restore', PARTITION[0])
        self.assertEqual(room.apply(order)['cells'], LEFT)
        self.assertEqual(room.finish('late')['fills'][0]['pigment'], '蓝')
