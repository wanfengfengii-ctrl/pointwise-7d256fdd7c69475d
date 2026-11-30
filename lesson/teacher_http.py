import argparse

from dispatch.gate_orders import initialize_gate_orders, issue_gate_order
from dispatch.orders import initialize_orders, issue_order
from dispatch.pickup import initialize_pickups, pickup_order
from dispatch.receipts import initialize_receipt_links
from dispatch.status import query_receipt
from lesson.service import BusinessError, TransportError, database, make_server, post_json, run_server, text
from proof.catalog import get_preview, initialize_previews
from proof.preview import create_preview
from proof.snapshot import initialize_views, save_view


def _remote_receipt(projector_port, class_id, order_id):
    try:
        status, receipt = post_json(projector_port, '/first-receipt', {
            'class_id': class_id, 'order_id': order_id,
        })
    except TransportError:
        return None
    return receipt if status == 200 else None


def handle_teacher_request(connection, projector_port, path, body):
    class_id = text(body.get('class_id'), 'class_id')
    if path in ('/open', '/view'):
        try:
            status, result = post_json(projector_port, path, body)
        except TransportError as exc:
            raise BusinessError(503, 'projector_unavailable') from exc
        if status != 200 or path == '/open':
            return status, result
        return 200, save_view(connection, class_id, result).as_dict()
    if path == '/preview':
        preview = create_preview(
            connection, class_id, text(body.get('view_id'), 'view_id'),
            body.get('seed'), body.get('pigment'),
        )
        return 200, preview.as_dict()
    if path == '/preview/get':
        return 200, get_preview(connection, class_id, text(body.get('preview_id'), 'preview_id')).as_dict()
    if path == '/issue':
        order = issue_order(
            connection, class_id, text(body.get('preview_id'), 'preview_id'),
            text(body.get('request_id'), 'request_id'),
        )
        return 200, {
            'class_id': class_id, 'preview_id': order.preview_id, 'request_id': order.request_id,
            'order_id': order.order_id, 'pickup_id': order.pickup_id,
        }
    if path == '/pickup':
        return 200, pickup_order(connection, class_id, text(body.get('order_id'), 'order_id'))
    if path == '/gate-order':
        return 200, issue_gate_order(
            connection, class_id, body.get('request_id'), body.get('view_id'),
            body.get('edge'), body.get('seed'), body.get('pigment'),
        )
    if path == '/receipt':
        return 200, query_receipt(
            connection, class_id, text(body.get('request_id'), 'request_id'),
            lambda lesson, order: _remote_receipt(projector_port, lesson, order),
        )
    raise BusinessError(404, 'route_not_found')


def serve_teacher(db_path, projector_port, port=0):
    with database(db_path) as connection:
        initialize_views(connection)
        initialize_previews(connection)
        initialize_orders(connection)
        initialize_gate_orders(connection)
        initialize_pickups(connection)
        initialize_receipt_links(connection)

    def dispatch(path, body):
        with database(db_path) as connection:
            return handle_teacher_request(connection, projector_port, path, body)

    return make_server(port, dispatch)


def main():
    parser = argparse.ArgumentParser(description='Teacher proof and dispatch service')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8762)
    parser.add_argument('--projector-port', type=int, required=True)
    args = parser.parse_args()
    run_server(serve_teacher(args.db, args.projector_port, args.port))


if __name__ == '__main__':
    main()
