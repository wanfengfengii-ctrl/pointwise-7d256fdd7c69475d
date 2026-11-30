import unittest

from tests.support import Classroom, scenario


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.room = self.enterContext(Classroom())
        self.room.open()

    def test_wrong_class(self):
        room = self.room
        room.open('B')
        proof = room.preview('B')
        result = room.at_teacher('/issue', preview_id=proof['preview_id'], request_id='first', status=409)
        missing = room.at_teacher('/receipt', request_id='first', status=404)
        b_order = room.issue(proof, 'first')
        room.at_teacher('/pickup', order_id=b_order['order_id'], status=404)
        self.assertEqual(room.at_teacher('/preview/get', 'B', preview_id=proof['preview_id']), proof)
        scenario(
            'wrong_class', {'request_class': 'A', 'preview_class': 'B', 'request_id': 'first'},
            {'error': 'wrong_class'}, result, {'error': 'order_not_found'}, missing,
            ['proof/catalog.py', 'dispatch/orders.py', 'dispatch/status.py'],
            'The preview belongs to B and A has never successfully issued first.',
        )

    def test_fixed_issue_and_pickup_replays(self):
        room = self.room
        blue = room.preview()
        red = room.preview(pigment='红')
        issued = room.issue(blue, 'same')
        pickup = room.pickup(issued)
        self.assertEqual(pickup['pickup_id'], issued['pickup_id'])
        self.assertEqual(room.issue(blue, 'same'), issued)
        changed = room.at_teacher('/issue', preview_id=red['preview_id'], request_id='same', status=409)
        self.assertEqual(changed, {'error': 'request_conflict'})
        room.stop_teacher()
        room.start_teacher()
        self.assertEqual(room.pickup(issued), pickup)
        self.assertEqual(pickup['order']['pigment'], '蓝')
        self.assertEqual(pickup['order']['preview_id'], blue['preview_id'])

    def test_unknown_pickup_and_unverified_before_delivery(self):
        room = self.room
        self.assertEqual(room.at_teacher('/pickup', order_id='unknown', status=404), {'error': 'order_not_found'})
        issued = room.issue(room.preview(), 'pending')
        self.assertEqual(room.at_teacher('/receipt', request_id='pending'), {'status': 'unverified'})
        order = room.pickup(issued)['order']
        self.assertEqual(room.receipt(order), {'status': 'unverified'})
        self.assertEqual(room.first_receipt(order, status=404), {'error': 'receipt_not_found'})
        self.assertEqual(room.canvas()['colors'], [])
