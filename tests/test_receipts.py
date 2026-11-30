import unittest

from tests.support import Classroom, LEFT, PARTITION, apply_with_lost_reply, colored, scenario


class ReceiptTests(unittest.TestCase):
    def test_replay_after_commit_lost_and_projector_process_restart(self):
        with Classroom(subprocess_projector=True) as room:
            room.open()
            room.partition()
            order = room.order()
            room.stop_teacher()
            actual = apply_with_lost_reply(room, order)
            self.assertEqual(room.first_receipt(order), actual)
            room.stop_projector()
            room.start_projector()
            room.contour('door-open', PARTITION[0], 'remove')
            board = room.canvas()
            self.assertEqual(room.at_projector('/open', rows=2, cols=3, palette=['蓝', '红'])['phase'], 'open')
            self.assertEqual(room.canvas(), board)
            replayed = room.apply(order)
            self.assertEqual(room.apply({**order, 'pigment': '红'}, status=409), {'error': 'request_conflict'})
            self.assertEqual(room.canvas(), board)
            self.assertEqual(room.first_receipt(order), actual)
            room.start_teacher()
            self.assertEqual(room.receipt(order), {'status': 'verified', 'receipt': actual})
            record = room.finish('lost-reply')
            self.assertEqual(len(record['fills']), 1)
            self.assertEqual(record['fills'][0]['first_receipt'], actual['first_receipt'])
            self.assertEqual(actual['cells'], LEFT)
            self.assertEqual(actual['pigment'], '蓝')
            self.assertTrue(actual['first_receipt'])
            scenario(
                'replay', {'original_cells': LEFT, 'opened_after_commit': PARTITION[0], 'client_lost_reply': True},
                actual, replayed, {'colors': colored(LEFT, '蓝'), 'sequence': 4, 'fills': 1},
                {'colors': board['colors'], 'sequence': board['sequence'], 'fills': len(record['fills'])},
                ['board/fills.py', 'board/journal.py', 'dispatch/receipts.py', 'close/provenance.py'],
                'Compare to the actual forwarded commit and independently count two walls, one fill and one wall removal.',
            )

    def test_verified_link_and_unverified_order_while_projector_unavailable(self):
        with Classroom() as room:
            room.open()
            room.partition()
            first = room.order('verified')
            second = room.order('pending')
            actual = room.apply(first)
            verified = {'status': 'verified', 'receipt': actual}
            self.assertEqual(room.receipt(first), verified)
            room.stop_projector()
            self.assertEqual(room.receipt(first), verified)
            self.assertEqual(room.receipt(second), {'status': 'unverified'})
            self.assertEqual(room.at_teacher('/view', status=503), {'error': 'projector_unavailable'})

    def test_wrong_class_delivery_cannot_use_another_board(self):
        with Classroom() as room:
            room.open()
            room.open('B')
            order = room.order()
            self.assertEqual(room.at_projector('/apply', 'B', order=order, status=409), {'error': 'wrong_class'})
            self.assertEqual(room.canvas('B')['sequence'], 0)
            self.assertEqual(room.canvas('B')['colors'], [])
            self.assertEqual(room.apply(order)['sequence'], 1)
