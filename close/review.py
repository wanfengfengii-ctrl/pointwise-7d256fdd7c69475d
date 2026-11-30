from close.archive import get_record
from lesson.service import BusinessError


def review_class(connection, class_id, finish_id):
    record = get_record(connection, class_id, finish_id)
    if record is None:
        raise BusinessError(404, 'record_not_found')
    return record
