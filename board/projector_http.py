import argparse

from board.canvas import colors_as_list, initialize_canvas, read_colors
from board.contours import edit_contour, initialize_contours
from board.fills import apply_order
from board.gates import gate_receipt, initialize_gates, present_gate
from board.journal import initialize_journal, read_first_receipt
from board.view import capture_view
from close.archive import initialize_archive
from close.finalize import finish_class
from close.review import review_class
from lesson.service import BusinessError, database, make_server, run_server, text, transaction
from lesson.session import initialize_sessions, open_class


def handle_projector_request(connection, path, body):
    class_id = text(body.get('class_id'), 'class_id')
    if path == '/open':
        session = open_class(connection, class_id, body.get('rows'), body.get('cols'), body.get('palette'))
        return 200, session.as_dict()
    if path in ('/view', '/canvas'):
        with transaction(connection):
            view = capture_view(connection, class_id).as_dict()
            if path == '/canvas':
                view['colors'] = colors_as_list(read_colors(connection, class_id))
        return 200, view
    if path == '/contour':
        return 200, edit_contour(
            connection, class_id, body.get('operation_id'), body.get('edge'),
            body.get('action'), body.get('gate_id'),
        )
    if path == '/gate-present':
        return 200, present_gate(connection, class_id, body.get('gate'))
    if path == '/gate-receipt':
        return 200, gate_receipt(connection, class_id, body.get('gate_id'))
    if path == '/apply':
        result = apply_order(connection, class_id, body.get('order'))
        return (409 if result['status'] == 'reproof' else 200), result
    if path == '/first-receipt':
        receipt = read_first_receipt(connection, class_id, text(body.get('order_id'), 'order_id'))
        if receipt is None:
            raise BusinessError(404, 'receipt_not_found')
        return 200, receipt.as_receipt()
    if path in ('/finish', '/review'):
        operation = finish_class if path == '/finish' else review_class
        return 200, operation(connection, class_id, text(body.get('finish_id'), 'finish_id'))
    raise BusinessError(404, 'route_not_found')


def serve_projector(db_path, port=0):
    with database(db_path) as connection:
        initialize_sessions(connection)
        initialize_canvas(connection)
        initialize_contours(connection)
        initialize_gates(connection)
        initialize_journal(connection)
        initialize_archive(connection)

    def dispatch(path, body):
        with database(db_path) as connection:
            return handle_projector_request(connection, path, body)

    return make_server(port, dispatch)


def main():
    parser = argparse.ArgumentParser(description='Local classroom projection service')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8761)
    args = parser.parse_args()
    run_server(serve_projector(args.db, args.port))


if __name__ == '__main__':
    main()
