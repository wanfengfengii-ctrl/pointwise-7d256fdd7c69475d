import http.client
import json
import sqlite3
from contextlib import closing, contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class BusinessError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


class TransportError(Exception):
    pass


def text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise BusinessError(400, 'invalid_' + field)
    try:
        value.encode('utf-8')
    except UnicodeError as exc:
        raise BusinessError(400, 'invalid_' + field) from exc
    return value


def json_text(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def stable_id(kind, value):
    digest = sha256(json_text(value).encode('ascii')).hexdigest()
    return f'{kind}-{digest}'


@contextmanager
def database(path):
    with closing(sqlite3.connect(path, isolation_level=None, timeout=10)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys = ON')
        yield connection


@contextmanager
def transaction(connection, *, write=False):
    connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def _parse_request(handler):
    try:
        length = int(handler.headers.get('Content-Length', '0'))
        if length <= 0:
            raise ValueError('empty body')
        body = json.loads(handler.rfile.read(length))
    except (ValueError, RecursionError) as exc:
        raise BusinessError(400, 'invalid_json') from exc
    if not isinstance(body, dict):
        raise BusinessError(400, 'invalid_json_object')
    return body


def make_server(port, dispatch):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            try:
                status, result = dispatch(self.path, _parse_request(self))
            except BusinessError as exc:
                status, result = exc.status, {'error': exc.code}
            except sqlite3.Error:
                status, result = 500, {'error': 'storage_error'}
            response = json_text(result).encode('ascii')
            try:
                self.send_response(status)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(response)))
                self.end_headers()
                self.wfile.write(response)
            except (BrokenPipeError, ConnectionResetError):
                return

        def log_message(self, format, *args):
            pass

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def post_json(port, path, body):
    try:
        with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=15)) as client:
            client.request('POST', path, json_text(body), {'Content-Type': 'application/json'})
            response = client.getresponse()
            result = json.loads(response.read())
            if not isinstance(result, dict):
                raise ValueError('expected JSON object')
            return response.status, result
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise TransportError(f'no usable response for {path}') from exc


def run_server(server):
    with server:
        print(json_text({'port': server.server_port}), flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return
