import argparse

from lesson.service import TransportError, json_text, post_json
from tests.support import Classroom, colored, reply_dropper

LEFT, RIGHT, THIRD = [0, 0], [0, 1], [0, 2]
WALL, EXTRA = [LEFT, RIGHT], [RIGHT, THIRD]
BLUE = colored([LEFT], "blue")
BOTH = BLUE + colored([RIGHT], "red")


def equal(actual, expected):
    if actual != expected:
        raise AssertionError(f"expected {expected!r}, got {actual!r}")


def prepare(room, name, cols=2):
    room.open(name, rows=1, cols=cols, palette=["blue", "red"])
    room.contour("no-op", WALL, "remove", name)
    room.contour("partition", WALL, class_id=name)
    blue = room.order("blue", name, seed=LEFT, pigment="blue")
    room.apply(blue)
    return room.at_teacher("/view", name)["view_id"], blue


def baseline(room):
    name = "ordinary"
    view_id, blue = prepare(room, name)
    old = room.order("old-red", name, view_id=view_id, seed=RIGHT, pigment="red")
    cut = room.contour("cut", WALL, "remove", name)
    equal(cut["walls"], [])
    rejected = room.apply(old, status=409)
    equal(rejected["status"], "reproof")
    equal(room.canvas(name)["colors"], BLUE)
    fresh = room.order("fresh-red", name, seed=RIGHT, pigment="red")
    applied = room.apply(fresh)
    equal(applied["cells"], [LEFT, RIGHT])
    record = room.finish("ordinary-end", name)
    equal(record["colors"], colored([LEFT, RIGHT], "red"))
    equal([f["first_receipt"] for f in record["fills"]],
          [room.first_receipt(blue)["first_receipt"], applied["first_receipt"]])
    print(json_text({"cut": cut, "old_order": rejected, "ordinary_record": record}))


def issue(room, name, view_id, **changes):
    fields = {"request_id": "gate-request", "view_id": view_id,
              "edge": WALL, "seed": LEFT, "pigment": "red"}
    return room.at_teacher("/gate-order", name, **(fields | changes))


def present(room, name, gate):
    return room.at_projector("/gate-present", name, gate=gate)


def read_gate(room, name, gate):
    return room.at_projector("/gate-receipt", name, gate_id=gate["gate_id"])


def terminal(receipt, gate, state):
    equal(receipt["status"], state)
    equal(receipt["gate"], gate)
    equal(receipt["operation_id"], "cut")


def offline(room):
    name = "offline"
    view_id, _ = prepare(room, name)
    gate = issue(room, name, view_id)
    equal(gate["approved_cells"], [RIGHT])
    room.stop_teacher()
    room.start_teacher()
    equal(issue(room, name, view_id), gate)
    issue(room, name, view_id, pigment="blue", status=409)
    room.stop_teacher()
    equal(present(room, name, gate)["status"], "pending")
    before = room.canvas(name)
    room.contour("no-op", WALL, "remove", name)
    equal(room.canvas(name), before)
    request = {"class_id": name, "operation_id": "cut", "edge": WALL,
               "action": "remove", "gate_id": gate["gate_id"]}
    with reply_dropper(room.projector.port) as (port, forwarded):
        try:
            post_json(port, "/contour", request)
        except TransportError:
            pass
        else:
            raise AssertionError("expected the forwarded response to be dropped")
        outcome = forwarded.get(timeout=5)
        if isinstance(outcome, Exception):
            raise outcome
        equal(outcome[0], 200)
    after = room.canvas(name)
    equal((after["walls"], after["colors"]), ([], BOTH))
    result = read_gate(room, name, gate)
    terminal(result, gate, "applied")
    equal((result["cells"], result["pigment"]), ([RIGHT], "red"))
    room.stop_projector()
    room.start_projector()
    room.at_projector("/contour", **request)
    equal(room.canvas(name), after)
    equal(read_gate(room, name, gate), result)
    record = room.finish("offline-end", name)
    equal(record["colors"], BOTH)
    equal([p["cells"] for p in record["coverage"]["by_pigment"]], [1, 1])
    equal(len(record["fills"]), 2)
    equal(record["fills"][1]["first_receipt"], result["first_receipt"])
    equal(read_gate(room, name, gate), result)
    print(json_text({"gate_terminal": result, "record": record}))
    room.start_teacher()


def plain_cut(room, policy):
    name = "unattached"
    view_id, _ = prepare(room, name)
    gate = issue(room, name, view_id)
    equal(present(room, name, gate)["status"], "pending")
    cut = room.contour("cut", WALL, "remove", name)
    result = read_gate(room, name, gate)
    bound = policy == "on_present"
    terminal(result, gate, "applied" if bound else "missed")
    if not bound:
        equal((result["reason"], result["sequence"]), ("unbound", cut["sequence"]))
    colors = BOTH if bound else BLUE
    equal(room.canvas(name)["colors"], colors)
    room.contour("rebuild", WALL, class_id=name)
    room.contour("second-cut", WALL, "remove", name)
    equal(present(room, name, gate), result)
    record = room.finish("unattached-end", name)
    equal(record["colors"], colors)
    equal(len(record["fills"]), 2 if bound else 1)
    print(json_text({"unattached": result, "record": record}))


def changed_region(room):
    name = "region-changed"
    view_id, _ = prepare(room, name, cols=3)
    gate = issue(room, name, view_id)
    equal(gate["approved_cells"], [RIGHT, THIRD])
    present(room, name, gate)
    room.contour("split-right", EXTRA, class_id=name)
    room.at_projector("/contour", name, operation_id="cut", edge=WALL,
                      action="remove", gate_id=gate["gate_id"])
    result = read_gate(room, name, gate)
    terminal(result, gate, "missed")
    equal(result["reason"], "region_changed")
    canvas = room.canvas(name)
    equal((canvas["walls"], canvas["colors"]), ([EXTRA], BLUE))
    room.contour("join-right", EXTRA, "remove", name)
    equal(read_gate(room, name, gate), result)
    print(json_text({"changed_region": result, "canvas_at_cut": canvas}))


def main():
    parser = argparse.ArgumentParser(description="Run the classroom gate examples")
    parser.add_argument("mode", choices=("baseline", "on_present", "on_contour"))
    mode = parser.parse_args().mode
    with Classroom(subprocess_projector=True) as room:
        if mode == "baseline":
            baseline(room)
        else:
            offline(room)
            plain_cut(room, mode)
            changed_region(room)


if __name__ == "__main__":
    main()
