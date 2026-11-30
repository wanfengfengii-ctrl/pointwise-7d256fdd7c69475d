import argparse
import json
import queue
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from board.projector_http import serve_projector
from lesson.service import TransportError, json_text, post_json
from lesson.teacher_http import serve_teacher

LEFT = [[0, 0], [1, 0]]
PARTITION = [[[0, 0], [0, 1]], [[1, 0], [1, 1]]]
FAR_WALL = [[0, 2], [1, 2]]


def expect(port, path, body, status=200):
    actual_status, result = post_json(port, path, body)
    if actual_status != status:
        raise AssertionError(f'{path}: expected {status}, got {actual_status} {result!r}')
    return result


def scenario(case_id, inputs, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    if actual != expected or downstream_actual != downstream_expected:
        raise AssertionError(
            f'{case_id}: {actual!r} / {downstream_actual!r} != {expected!r} / {downstream_expected!r}'
        )
    print('POINTWISE_SCENARIO ' + json_text({
        'case_id': case_id, 'input': inputs, 'expected': expected, 'actual': actual,
        'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
        'code_paths': code_paths, 'oracle': oracle,
    }), flush=True)


class RunningHTTP:
    def __init__(self, server):
        self.server = server
        self.port = server.server_port
        self.thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        if self.thread.is_alive():
            raise AssertionError('loopback server did not stop')


class ProjectorProcess:
    def __init__(self, db_path):
        self.process = subprocess.Popen(
            [sys.executable, '-B', '-m', 'board.projector_http', '--db', str(db_path), '--port', '0'],
            stdout=subprocess.PIPE, text=True, encoding='utf-8',
        )
        ready = queue.Queue()
        reader = threading.Thread(target=lambda: ready.put(self.process.stdout.readline()), daemon=True)
        reader.start()
        try:
            line = ready.get(timeout=10)
            self.port = json.loads(line)['port']
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.process.stdout.close()


class Classroom:
    def __init__(self, *, subprocess_projector=False):
        self.subprocess_projector = subprocess_projector
        self.projector = None
        self.teacher = None

    def __enter__(self):
        self.directory = tempfile.TemporaryDirectory(prefix='qinghe-')
        self.projector_db = Path(self.directory.name) / 'projector.sqlite'
        self.teacher_db = Path(self.directory.name) / 'teacher.sqlite'
        try:
            self.start_projector()
            self.start_teacher()
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, exc_type, exc, traceback):
        try:
            self.stop_teacher()
        finally:
            try:
                self.stop_projector()
            finally:
                self.directory.cleanup()

    def start_projector(self):
        if self.subprocess_projector:
            self.projector = ProjectorProcess(self.projector_db)
        else:
            self.projector = RunningHTTP(serve_projector(self.projector_db))

    def start_teacher(self):
        self.teacher = RunningHTTP(serve_teacher(self.teacher_db, self.projector.port))

    def stop_projector(self):
        if self.projector is not None:
            self.projector.close()
            self.projector = None

    def stop_teacher(self):
        if self.teacher is not None:
            self.teacher.close()
            self.teacher = None

    def at_teacher(self, path, class_id='A', *, status=200, **fields):
        return expect(self.teacher.port, path, {'class_id': class_id, **fields}, status)

    def at_projector(self, path, class_id='A', *, status=200, **fields):
        return expect(self.projector.port, path, {'class_id': class_id, **fields}, status)

    def open(self, class_id='A', rows=2, cols=3, palette=None):
        pigments = ['蓝', '红'] if palette is None else palette
        return self.at_teacher('/open', class_id, rows=rows, cols=cols, palette=pigments)

    def contour(self, operation_id, edge, action='add', class_id='A', *, status=200):
        return self.at_projector('/contour', class_id, operation_id=operation_id, edge=edge, action=action, status=status)

    def partition(self, class_id='A'):
        for index, edge in enumerate(PARTITION):
            self.contour(f'partition-{index}', edge, class_id=class_id)

    def preview(self, class_id='A', *, seed=(0, 0), pigment='蓝', view_id=None):
        if view_id is None:
            view_id = self.at_teacher('/view', class_id)['view_id']
        return self.at_teacher('/preview', class_id, view_id=view_id, seed=seed, pigment=pigment)

    def issue(self, preview, request_id):
        return self.at_teacher('/issue', preview['class_id'], preview_id=preview['preview_id'], request_id=request_id)

    def pickup(self, issued):
        return self.at_teacher('/pickup', issued['class_id'], order_id=issued['order_id'])

    def order(self, request_id='fill', class_id='A', **selection):
        return self.pickup(self.issue(self.preview(class_id, **selection), request_id))['order']

    def apply(self, order, *, status=200):
        return self.at_projector('/apply', order['class_id'], order=order, status=status)

    def canvas(self, class_id='A'):
        return self.at_projector('/canvas', class_id)

    def receipt(self, order):
        return self.at_teacher('/receipt', order['class_id'], request_id=order['request_id'])

    def first_receipt(self, order, *, status=200):
        return self.at_projector('/first-receipt', order['class_id'], order_id=order['order_id'], status=status)

    def finish(self, finish_id, class_id='A', *, status=200):
        return self.at_projector('/finish', class_id, finish_id=finish_id, status=status)

    def review(self, finish_id, class_id='A', *, status=200):
        return self.at_projector('/review', class_id, finish_id=finish_id, status=status)


@contextmanager
def reply_dropper(projector_port):
    forwarded = queue.Queue()

    class DropAfterForward(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            try:
                forwarded.put(post_json(projector_port, self.path, body))
            except Exception as exc:
                forwarded.put(exc)
            self.close_connection = True

        def log_message(self, format, *args):
            pass

    server = RunningHTTP(ThreadingHTTPServer(('127.0.0.1', 0), DropAfterForward))
    try:
        yield server.port, forwarded
    finally:
        server.close()


def apply_with_lost_reply(room, order):
    with reply_dropper(room.projector.port) as (port, forwarded):
        try:
            post_json(port, '/apply', {'class_id': order['class_id'], 'order': order})
        except TransportError:
            pass
        else:
            raise AssertionError('delivery unexpectedly received a reply')
        outcome = forwarded.get(timeout=5)
    if isinstance(outcome, Exception):
        raise outcome
    status, result = outcome
    if status != 200 or result['status'] != 'applied':
        raise AssertionError(f'forwarded fill did not commit: {outcome!r}')
    return result


def colored(cells, pigment):
    return [{'cell': cell, 'pigment': pigment} for cell in cells]


def demo(sample):
    class_id = sample['class_id']
    blue, red = sample['palette']
    left = sample['expected_left_cells']
    with Classroom(subprocess_projector=True) as room:
        room.open(class_id, sample['rows'], sample['cols'], sample['palette'])
        for index, edge in enumerate(sample['partition']):
            room.contour(f'partition-{index}', edge, class_id=class_id)
        proof = room.preview(class_id, seed=sample['seed'], pigment=blue)
        first = room.pickup(room.issue(proof, sample['first_request_id']))['order']
        if room.receipt(first) != {'status': 'unverified'}:
            raise AssertionError('pickup was reported as painting')
        room.stop_teacher()
        room.contour('far-edit', sample['far_wall'], class_id=class_id)
        applied = apply_with_lost_reply(room, first)
        room.stop_projector()
        room.start_projector()
        room.contour('restore-far', sample['far_wall'], 'remove', class_id)
        if room.apply(first) != applied:
            raise AssertionError('replayed first delivery did not return its original receipt')
        room.start_teacher()
        if room.receipt(first) != {'status': 'verified', 'receipt': applied}:
            raise AssertionError('teacher could not recover actual paint')
        second = room.order(sample['second_request_id'], class_id, seed=sample['seed'], pigment=red)
        recolored = room.apply(second)
        record = room.finish(sample['finish_id'], class_id)
        if record != room.review(sample['finish_id'], class_id):
            raise AssertionError('frozen record changed')
        empty_id = sample['empty_class_id']
        room.open(empty_id, sample['rows'], sample['cols'], sample['palette'])
        empty = room.finish(sample['empty_finish_id'], empty_id)
        scenario(
            'close_class', sample, {'cells': left, 'first_pigment': blue, 'second_pigment': red},
            {'cells': proof['cells'], 'first_pigment': applied['pigment'], 'second_pigment': recolored['pigment']},
            {'colors': colored(left, red), 'counts': [0, 2], 'fill_pigments': [blue, red], 'empty': [0, 0]},
            {'colors': record['colors'], 'counts': [item['cells'] for item in record['coverage']['by_pigment']],
             'fill_pigments': [fill['pigment'] for fill in record['fills']],
             'empty': [empty['coverage']['painted'], len(empty['fills'])]},
            ['proof/region.py', 'board/fills.py', 'board/journal.py', 'close/finalize.py', 'close/coverage.py'],
            'Two walls isolate column zero. Both fills touch those two cells and only the second color remains.',
        )
        print(json_text({'record': record, 'empty_record': empty}), flush=True)


def main():
    parser = argparse.ArgumentParser(description='Run a sample classroom day over loopback')
    parser.add_argument('sample', type=Path)
    args = parser.parse_args()
    with args.sample.open(encoding='utf-8') as file:
        demo(json.load(file))


if __name__ == '__main__':
    main()
