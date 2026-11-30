from enum import Enum

from dispatch.orders import find_order_by_request
from dispatch.receipts import read_receipt_link, reconcile_receipt


class OrderStatus(str, Enum):
    UNVERIFIED = 'unverified'
    VERIFIED = 'verified'


def query_receipt(connection, class_id, request_id, lookup):
    order = find_order_by_request(connection, class_id, request_id)
    receipt = read_receipt_link(connection, order.order_id)
    if receipt is None:
        receipt = reconcile_receipt(connection, order, lookup(class_id, order.order_id))
    if receipt is None:
        return {'status': OrderStatus.UNVERIFIED.value}
    return {'status': OrderStatus.VERIFIED.value, 'receipt': receipt}
