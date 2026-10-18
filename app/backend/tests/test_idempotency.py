from rxpharma.contracts.envelopes import Command
from rxpharma.kernel.event_store import EventStore


def test_same_correlation_dedupes(container):
    bus, db = container["command_bus"], container["db"]
    r1 = bus.dispatch(Command(name="admin.ping", payload={"note": "a"}, correlation="X"))
    r2 = bus.dispatch(Command(name="admin.ping", payload={"note": "a"}, correlation="X"))
    assert r1.replayed is False
    assert r2.replayed is True
    assert r1.events == r2.events
    with db.session() as s:
        assert len(EventStore.all_ordered(s)) == 1


def test_distinct_correlations_two_events(container):
    bus, db = container["command_bus"], container["db"]
    bus.dispatch(Command(name="admin.ping", payload={"note": "a"}, correlation="A"))
    bus.dispatch(Command(name="admin.ping", payload={"note": "b"}, correlation="B"))
    with db.session() as s:
        assert len(EventStore.all_ordered(s)) == 2
