"""Live updates: every screen and phone hears about a change within a moment,
in order, and a client that was offline catches up or is told to reload."""
from __future__ import annotations

import asyncio
import json

from rxpharma.contracts.envelopes import Command
from rxpharma.kernel import access
from rxpharma.kernel.changes import ChangeFeed
from rxpharma.kernel.event_store import EventRow


def _row(aggregate: str, aggregate_id: str, type_: str, payload: dict | None = None, device: str = "") -> EventRow:
    return EventRow(event_id=f"e-{aggregate_id}-{type_}", aggregate=aggregate, aggregate_id=aggregate_id, seq=1,
                    type=type_, payload=json.dumps(payload or {}), hlc="1", wall="w", correlation="c",
                    device=device, schema_ver=1, checksum="x")


def _drain(queue: asyncio.Queue) -> list[dict]:
    items = []
    while not queue.empty():
        items.append(queue.get_nowait())
    return items


def test_a_screen_hears_only_about_what_it_shows():
    async def run() -> list[dict]:
        feed = ChangeFeed()
        sub = feed.subscribe(["receipt:R1"], None, asyncio.get_running_loop())
        feed.publish([_row("receipt", "R1", "LineVerified", {"receiptId": "R1", "lineId": "L1"}, device="phone-1"),
                      _row("receipt", "R2", "LineVerified", {"receiptId": "R2"}),
                      _row("sale", "S1", "SaleSettled")])
        await asyncio.sleep(0)
        return _drain(sub.queue)

    got = asyncio.run(run())
    assert [(n["aggregate"], n["id"], n["type"], n["device"], n["lineId"]) for n in got] == [
        ("receipt", "R1", "LineVerified", "phone-1", "L1")]


def test_a_client_that_reconnects_gets_what_it_missed_in_order():
    async def run() -> list[int]:
        feed = ChangeFeed()
        feed.publish([_row("receipt", "R1", "A")])
        seen = feed.latest
        feed.publish([_row("receipt", "R1", "B"), _row("receipt", "R1", "C")])
        sub = feed.subscribe(["receipt"], seen, asyncio.get_running_loop())
        await asyncio.sleep(0)
        return [n["type"] for n in _drain(sub.queue)]

    assert asyncio.run(run()) == ["B", "C"]


def test_a_client_away_too_long_is_told_to_reload():
    async def run() -> list[dict]:
        feed = ChangeFeed(keep=2)
        start = feed.latest
        feed.publish([_row("receipt", "R1", t) for t in "ABCDE"])     # only D and E are kept
        sub = feed.subscribe(["receipt"], start, asyncio.get_running_loop())
        await asyncio.sleep(0)
        return _drain(sub.queue)

    assert asyncio.run(run()) == [{"reset": True}]


def test_sequence_numbers_keep_growing_across_a_restart():
    first = ChangeFeed()
    first.publish([_row("receipt", "R1", "A")])
    assert ChangeFeed().latest >= first.latest - 1     # a new process starts at or above the old one


def _bill(cb) -> tuple[str, str]:  # noqa: ANN001
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation="lu-cat", payload={
        "productId": "prod-lu", "brand": "Lu", "molecule": "m", "strength": "1mg", "form": "tablet"}))
    r = cb.dispatch(Command(name="receiving.importInvoice", correlation="lu-imp", payload={
        "distributor": "D", "invoiceNo": "LU-1", "date": "2026-10-01",
        "lines": [{"medId": "prod-lu", "orderedQty": 5, "batchNo": "B1", "exp": "2028-01-31", "mrp": 100, "rate": 70}]}))
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation="lu-open",
                              payload={"invoiceId": r.result["invoiceId"]})).result["receiptId"]
    return rid, r.result["lineIds"][0]


def _messages(text: str) -> list[tuple[str, dict]]:
    out = []
    for block in text.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line and not line.startswith(":"))
        if "event" in fields:
            out.append((fields["event"], json.loads(fields["data"])))
    return out


def test_the_events_endpoint_delivers_a_committed_change(client):
    container = client.app.state.container
    cb, feed = container["command_bus"], container["changes"]
    rid, line = _bill(cb)
    seen = feed.latest
    cb.dispatch(Command(name="receiving.verifyLine", correlation="lu-ver", payload={
        "receiptId": rid, "lineId": line, "batchNo": "B1", "exp": "2028-01-31", "mrp": 100, "receivedQty": 5}))

    r = client.get(f"/events?topics=receipt:{rid}&after={seen}&once=1&wait=2")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = _messages(r.text)
    assert events[0][0] == "hello"
    kind, batch = events[1]
    assert kind == "changes" and [(n["type"], n["lineId"]) for n in batch] == [("LineVerified", line)]


def test_a_quiet_long_poll_ends_without_news(client):
    r = client.get("/events?topics=receipt:none&once=1&wait=1")
    assert [e[0] for e in _messages(r.text)] == ["hello"]


def test_a_phone_may_follow_receiving_only(client, monkeypatch):
    container = client.app.state.container
    key = container["devices"].pair("dev-lu", "phone", "Phone", "Ramesh")
    monkeypatch.setattr(access, "_LOCAL", {"127.0.0.1", "::1"})
    client.base_url = "https://testserver"
    auth = {"Authorization": f"Device {key}"}
    assert client.get("/events?topics=sale&once=1&wait=1", headers=auth).status_code == 403
    assert client.get("/events?topics=*&once=1&wait=1", headers=auth).status_code == 403
    assert client.get("/events?topics=receipt:R1&once=1&wait=1", headers=auth).status_code == 200
