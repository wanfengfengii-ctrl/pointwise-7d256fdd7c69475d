import unittest

from lesson.service import stable_id
from tests.support import Classroom, colored, scenario

LEFT, RIGHT, THIRD = [0, 0], [0, 1], [0, 2]
WALL, EXTRA = [LEFT, RIGHT], [RIGHT, THIRD]
GATE_KEYS = {
    'class_id', 'request_id', 'view_id', 'edge', 'seed', 'pigment',
    'gate_id', 'view_sequence', 'approved_cells',
}


def prepare(room, name, cols=2):
    room.open(name, rows=1, cols=cols, palette=['blue', 'red'])
    room.contour('partition', WALL, class_id=name)
    blue = room.order('blue', name, seed=LEFT, pigment='blue')
    room.apply(blue)
    view_id = room.at_teacher('/view', name)['view_id']
    return view_id, blue


def issue(room, name, view_id, status=200, **changes):
    fields = {'request_id': 'gate-request', 'view_id': view_id,
              'edge': WALL, 'seed': LEFT, 'pigment': 'red'}
    return room.at_teacher('/gate-order', name, status=status, **(fields | changes))


def present(room, name, gate, status=200):
    return room.at_projector('/gate-present', name, gate=gate, status=status)


def receipt(room, name, gate_id, status=200):
    return room.at_projector('/gate-receipt', name, gate_id=gate_id, status=status)


def cut(room, name, operation_id='cut', edge=WALL, gate_id=None, status=200):
    fields = {'operation_id': operation_id, 'edge': edge, 'action': 'remove'}
    if gate_id is not None:
        fields['gate_id'] = gate_id
    return room.at_projector('/contour', name, status=status, **fields)


class GateIssueTests(unittest.TestCase):
    def setUp(self):
        self.room = self.enterContext(Classroom())

    def test_issue_fields_replay_and_conflicts(self):
        room = self.room
        view_id, _ = prepare(room, 'G')
        gate = issue(room, 'G', view_id)
        self.assertEqual(set(gate), GATE_KEYS)
        self.assertEqual(gate['approved_cells'], [RIGHT])
        self.assertEqual(gate['view_sequence'], 2)
        self.assertEqual(gate['gate_id'], stable_id('gate', ['G', 'gate-request']))
        self.assertEqual(issue(room, 'G', view_id), gate)
        self.assertEqual(issue(room, 'G', view_id, edge=list(reversed(WALL))), gate)
        for changes in ({'pigment': 'blue'}, {'seed': RIGHT}, {'request_id': 'another'}):
            with self.subTest(changes=changes):
                self.assertEqual(issue(room, 'G', view_id, status=409, **changes),
                                 {'error': 'request_conflict'})
        room.contour('open', WALL, 'remove', class_id='G')
        room.contour('rebuild', WALL, class_id='G')
        new_view = room.at_teacher('/view', 'G')['view_id']
        self.assertEqual(issue(room, 'G', new_view, status=409), {'error': 'request_conflict'})
        room.stop_teacher()
        room.start_teacher()
        self.assertEqual(issue(room, 'G', view_id), gate)
        scenario(
            'gate_issue', {'edge': WALL, 'seed': LEFT, 'pigment': 'red'},
            {'approved_cells': [RIGHT], 'view_sequence': 2},
            {'approved_cells': gate['approved_cells'], 'view_sequence': gate['view_sequence']},
            {'replay': 'same_gate', 'changed_params': 'request_conflict'},
            {'replay': 'same_gate', 'changed_params': 'request_conflict'},
            ['dispatch/gate_payload.py', 'dispatch/gate_orders.py', 'proof/region.py'],
            'One gate per class: same request and params replay the original, any change conflicts.',
        )

    def test_issue_requires_wall_in_view_and_new_cells(self):
        room = self.room
        room.open('G', rows=1, cols=3, palette=['blue', 'red'])
        room.contour('partition', WALL, class_id='G')
        view_id = room.at_teacher('/view', 'G')['view_id']
        self.assertEqual(issue(room, 'G', view_id, status=400, edge=EXTRA),
                         {'error': 'gate_wall_not_in_view'})
        room.open('H', rows=2, cols=2, palette=['blue', 'red'])
        room.contour('top', WALL, class_id='H')
        open_view = room.at_teacher('/view', 'H')['view_id']
        self.assertEqual(issue(room, 'H', open_view, status=400),
                         {'error': 'gate_region_unchanged'})
        self.assertEqual(issue(room, 'H', 'missing-view', status=404), {'error': 'view_not_found'})
        self.assertEqual(issue(room, 'H', view_id, status=409), {'error': 'wrong_class'})


class GatePresentTests(unittest.TestCase):
    def setUp(self):
        self.room = self.enterContext(Classroom())

    def test_present_pending_and_receipt(self):
        room = self.room
        view_id, _ = prepare(room, 'G')
        gate = issue(room, 'G', view_id)
        pending = present(room, 'G', gate)
        self.assertEqual(pending, {'status': 'pending', 'gate': gate})
        self.assertEqual(present(room, 'G', gate), pending)
        self.assertEqual(receipt(room, 'G', gate['gate_id']), pending)
        self.assertEqual(receipt(room, 'G', 'gate-unknown', status=404), {'error': 'gate_not_found'})

    def test_present_validation(self):
        room = self.room
        view_id, _ = prepare(room, 'G')
        gate = issue(room, 'G', view_id)
        room.open('B', rows=1, cols=2, palette=['blue', 'red'])
        self.assertEqual(present(room, 'B', gate, status=409), {'error': 'wrong_class'})
        foreign = dict(gate, class_id='Missing')
        foreign['gate_id'] = stable_id('gate', ['Missing', gate['request_id']])
        self.assertEqual(present(room, 'Missing', foreign, status=404), {'error': 'class_not_found'})
        self.assertEqual(present(room, 'G', gate)['status'], 'pending')
        for bad, code in ((dict(gate, pigment='blue'), 'gate_conflict'),
                          (dict(gate, request_id='other'), 'gate_identity_conflict'),
                          (dict(gate, gate_id='gate-forged'), 'gate_identity_conflict'),
                          ({k: v for k, v in gate.items() if k != 'seed'}, 'invalid_gate')):
            with self.subTest(code=code):
                status = 400 if code == 'invalid_gate' else 409
                self.assertEqual(present(room, 'G', bad, status=status), {'error': code})
        self.assertEqual(present(room, 'G', gate)['status'], 'pending')
        other_view, _ = prepare(room, 'B')
        other = issue(room, 'B', other_view)
        present(room, 'B', other)
        self.assertEqual(receipt(room, 'G', other['gate_id'], status=409), {'error': 'wrong_class'})


class GateCutTests(unittest.TestCase):
    def setUp(self):
        self.room = self.enterContext(Classroom())

    def test_attached_cut_applies_and_replays(self):
        room = self.room
        view_id, blue = prepare(room, 'G')
        gate = issue(room, 'G', view_id)
        present(room, 'G', gate)
        result = cut(room, 'G', gate_id=gate['gate_id'])
        self.assertEqual((result['walls'], result['sequence']), ([], 4))
        self.assertEqual(room.canvas('G')['colors'], colored([LEFT], 'blue') + colored([RIGHT], 'red'))
        terminal = receipt(room, 'G', gate['gate_id'])
        self.assertEqual(terminal['status'], 'applied')
        self.assertEqual(terminal['gate'], gate)
        self.assertEqual((terminal['operation_id'], terminal['sequence']), ('cut', 3))
        self.assertEqual((terminal['cells'], terminal['pigment']), ([RIGHT], 'red'))
        first = room.at_projector('/first-receipt', 'G', order_id=gate['gate_id'])
        self.assertEqual(first['first_receipt'], terminal['first_receipt'])
        self.assertEqual(cut(room, 'G', gate_id=gate['gate_id']), result)
        self.assertEqual(receipt(room, 'G', gate['gate_id']), terminal)
        record = room.finish('G-end', 'G')
        self.assertEqual(record['fills'][-1]['first_receipt'], terminal['first_receipt'])
        self.assertEqual(record['fills'][-1]['cells'], [RIGHT])
        self.assertEqual(record['fills'][-1]['pigment'], 'red')
        self.assertEqual(receipt(room, 'G', gate['gate_id']), terminal)
        self.assertEqual(present(room, 'G', gate), terminal)
        scenario(
            'gate_attached_cut', {'edge': WALL, 'attached': True}, 'applied',
            terminal['status'], {'colors': 2, 'fills': 2},
            {'colors': len(record['colors']), 'fills': len(record['fills'])},
            ['board/contours.py', 'board/gates.py', 'board/journal.py', 'close/provenance.py'],
            'The presented gate is bound, so the attached first cut paints only the newly reachable cell.',
        )

    def test_plain_cut_applies_when_presented(self):
        room = self.room
        view_id, _ = prepare(room, 'G')
        gate = issue(room, 'G', view_id)
        present(room, 'G', gate)
        cut(room, 'G')
        terminal = receipt(room, 'G', gate['gate_id'])
        self.assertEqual(terminal['status'], 'applied')
        self.assertEqual((terminal['operation_id'], terminal['cells']), ('cut', [RIGHT]))
        self.assertEqual(room.canvas('G')['colors'], colored([LEFT], 'blue') + colored([RIGHT], 'red'))
        room.contour('rebuild', WALL, class_id='G')
        room.contour('second-cut', WALL, 'remove', class_id='G')
        self.assertEqual(receipt(room, 'G', gate['gate_id']), terminal)

    def test_late_present_missed_unbound(self):
        room = self.room
        view_id, _ = prepare(room, 'G')
        gate = issue(room, 'G', view_id)
        result = cut(room, 'G')
        terminal = present(room, 'G', gate)
        self.assertEqual(terminal['status'], 'missed')
        self.assertEqual(terminal['reason'], 'unbound')
        self.assertEqual((terminal['operation_id'], terminal['sequence']), ('cut', result['sequence']))
        self.assertEqual(receipt(room, 'G', gate['gate_id']), terminal)
        self.assertEqual(room.canvas('G')['colors'], colored([LEFT], 'blue'))
        room.contour('rebuild', WALL, class_id='G')
        room.contour('second-cut', WALL, 'remove', class_id='G')
        self.assertEqual(receipt(room, 'G', gate['gate_id']), terminal)
        record = room.finish('G-end', 'G')
        self.assertEqual(len(record['fills']), 1)
        scenario(
            'gate_late_present', {'first_cut_before_present': True}, ('missed', 'unbound'),
            (terminal['status'], terminal['reason']), {'fills': 1, 'colors': colored([LEFT], 'blue')},
            {'fills': len(record['fills']), 'colors': record['colors']},
            ['board/gates.py', 'board/contours.py', 'board/journal.py'],
            'A gate presented after the first real cut misses it and points at that cut.',
        )

    def test_region_changed_missed(self):
        room = self.room
        view_id, _ = prepare(room, 'G', cols=3)
        gate = issue(room, 'G', view_id)
        self.assertEqual(gate['approved_cells'], [RIGHT, THIRD])
        present(room, 'G', gate)
        room.contour('split-right', EXTRA, class_id='G')
        cut(room, 'G', gate_id=gate['gate_id'])
        terminal = receipt(room, 'G', gate['gate_id'])
        self.assertEqual((terminal['status'], terminal['reason']), ('missed', 'region_changed'))
        canvas = room.canvas('G')
        self.assertEqual((canvas['walls'], canvas['colors']), ([EXTRA], colored([LEFT], 'blue')))
        room.contour('join-right', EXTRA, 'remove', class_id='G')
        self.assertEqual(receipt(room, 'G', gate['gate_id']), terminal)

    def test_contour_attachment_conflicts(self):
        room = self.room
        view_id, _ = prepare(room, 'G', cols=3)
        gate = issue(room, 'G', view_id)
        present(room, 'G', gate)
        room.contour('split-right', EXTRA, class_id='G')
        self.assertEqual(cut(room, 'G', edge=EXTRA, gate_id=gate['gate_id'], status=409),
                         {'error': 'gate_edge_mismatch'})
        self.assertEqual(cut(room, 'G', gate_id='gate-unknown', status=404),
                         {'error': 'gate_not_found'})
        self.assertEqual(
            room.at_projector('/contour', 'G', operation_id='add-gate', edge=WALL,
                              action='add', gate_id=gate['gate_id'], status=400),
            {'error': 'invalid_gate_action'})
        result = cut(room, 'G', gate_id=gate['gate_id'])
        self.assertEqual(cut(room, 'G', status=409), {'error': 'contour_conflict'})
        self.assertEqual(cut(room, 'G', gate_id=gate['gate_id']), result)

    def test_noop_remove_replay_is_not_first_cut(self):
        room = self.room
        room.open('G', rows=1, cols=2, palette=['blue', 'red'])
        room.contour('noop', WALL, 'remove', class_id='G')
        room.contour('partition', WALL, class_id='G')
        view_id = room.at_teacher('/view', 'G')['view_id']
        gate = issue(room, 'G', view_id)
        room.contour('noop', WALL, 'remove', class_id='G')
        self.assertEqual(present(room, 'G', gate)['status'], 'pending')
        cut(room, 'G')
        self.assertEqual(receipt(room, 'G', gate['gate_id'])['status'], 'applied')

    def test_pending_gate_and_fresh_present_after_close(self):
        room = self.room
        view_id, _ = prepare(room, 'G')
        gate = issue(room, 'G', view_id)
        present(room, 'G', gate)
        room.finish('G-end', 'G')
        self.assertEqual(receipt(room, 'G', gate['gate_id'], status=409), {'error': 'class_closed'})
        self.assertEqual(present(room, 'G', gate, status=409), {'error': 'class_closed'})
        view_id, _ = prepare(room, 'H')
        late = issue(room, 'H', view_id)
        room.finish('H-end', 'H')
        self.assertEqual(present(room, 'H', late, status=409), {'error': 'class_closed'})


if __name__ == '__main__':
    unittest.main()
