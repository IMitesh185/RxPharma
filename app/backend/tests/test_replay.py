from sqlalchemy import select

from rxpharma.contexts.admin.projectors import PingProjector, PingRow
from rxpharma.contracts.envelopes import Command


def _snapshot(db):
    with db.session() as s:
        return [
            (r.event_id, r.seq, r.note, r.hlc, r.at)
            for r in s.execute(select(PingRow).order_by(PingRow.seq)).scalars()
        ]


def test_projection_rebuild_is_byte_identical(container):
    bus, db, projections = container["command_bus"], container["db"], container["projections"]
    for i in range(5):
        bus.dispatch(Command(name="admin.ping", payload={"note": f"n{i}"}, correlation=f"c{i}"))

    before = _snapshot(db)
    assert len(before) == 5

    with db.begin() as s:  # drop + replay from the event store (Database §13.5)
        projections.rebuild(s, PingProjector())

    after = _snapshot(db)
    assert before == after
