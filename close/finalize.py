from board.journal import list_fills_through
from board.view import capture_final_view
from close.archive import ClassRecord, get_record, lookup_finish_owner, save_record
from close.coverage import count_final_colors
from close.provenance import build_fill_refs
from lesson.lifecycle import mark_closed, require_open
from lesson.service import BusinessError, transaction


def finish_class(connection, class_id, finish_id):
    with transaction(connection, write=True):
        owner = lookup_finish_owner(connection, finish_id)
        if owner is not None:
            if owner != class_id:
                raise BusinessError(409, 'finish_conflict')
            return get_record(connection, class_id, finish_id)
        require_open(connection, class_id)
        view = capture_final_view(connection, class_id)
        events = list_fills_through(connection, class_id, view.sequence)
        record = ClassRecord(
            class_id, finish_id, view.sequence, view.colors,
            count_final_colors(view.session.palette, view.colors), build_fill_refs(events),
        )
        stored = save_record(connection, record)
        mark_closed(connection, class_id)
        return stored
