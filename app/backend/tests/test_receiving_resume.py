from __future__ import annotations

from rxpharma.api import build_container
from rxpharma.contracts.envelopes import Command, Query
from test_bring_in import _bring_in


def open_receipts(container):
    return container["query_bus"].dispatch(Query(name="receiving.getOpenReceipts", params={})).data


def test_newly_imported_bill_is_discoverable_before_any_line_is_checked(seeded, tmp_path):
    service, fetch_id = _bring_in(seeded, tmp_path)
    result = service.bring_in(fetch_id)
    pending = open_receipts(seeded)
    assert pending == [{
        "receiptId": result["receiptId"], "invoiceId": result["invoiceId"], "status": "opened",
        "invoiceNo": "INV-2045", "distributor": "AMI Enterprises", "date": pending[0]["date"],
        "lineCount": 3, "checkedCount": 0,
    }]
    assert seeded["query_bus"].dispatch(Query(name="mailbox.getInbound", params={})).data == []


def test_verified_progress_survives_restart_and_resume_is_idempotent(seeded, tmp_path, db_url):
    service, fetch_id = _bring_in(seeded, tmp_path)
    result = service.bring_in(fetch_id)
    receipt = seeded["query_bus"].dispatch(Query(name="receiving.getReceipt", params={"id": result["receiptId"]})).data
    line = receipt["invoice"]["lines"][0]
    seeded["command_bus"].dispatch(Command(name="receiving.verifyLine", correlation="verify-first", payload={
        "receiptId": result["receiptId"], "lineId": line["lineId"], "batchNo": line["batchNo"],
        "exp": "2028-04-30", "mrp": line["mrp"], "receivedQty": line["orderedQty"],
    }))
    restarted = build_container(db_url)
    summary = open_receipts(restarted)[0]
    assert summary["receiptId"] == result["receiptId"]
    assert summary["checkedCount"] == 1 and summary["lineCount"] == 3
    resumed = restarted["query_bus"].dispatch(Query(name="receiving.getReceipt", params={"id": summary["receiptId"]})).data
    assert resumed["invoice"]["lines"][0]["verified"]
    assert resumed["invoice"]["lines"][0]["exp"] == "2028-04-30"
    assert service.bring_in(fetch_id)["receiptId"] == result["receiptId"]
    assert len(open_receipts(restarted)) == 1
    # every line is said for before Add to stock; the two unchecked ones did not arrive
    for i, other in enumerate(resumed["invoice"]["lines"][1:]):
        restarted["command_bus"].dispatch(Command(name="receiving.verifyLine", correlation=f"verify-rest-{i}", payload={
            "receiptId": summary["receiptId"], "lineId": other["lineId"], "batchNo": other["batchNo"] or "NA",
            "exp": "2028-04-30", "mrp": other["mrp"] or 100, "receivedQty": 0,
        }))
    restarted["command_bus"].dispatch(Command(name="receiving.acceptGoods", correlation="accept", payload={"receiptId": summary["receiptId"]}))
    assert open_receipts(restarted) == []