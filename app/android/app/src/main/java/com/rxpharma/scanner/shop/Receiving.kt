package com.rxpharma.scanner.shop

import org.json.JSONObject

/**
 * The receiving calls this phone makes, in one place so the exact requests are also
 * tried against a real shop server in tests (LiveShopTest). Calls block.
 */
class Receiving(private val api: ShopApi) {

    fun openBills(): List<OpenBill> = Parse.openBills(api.query("receiving.getOpenReceipts"))

    /** The bill with its lines, scans and counts; null once it is no longer open. */
    fun bill(receiptId: String): Bill? =
        (api.query("receiving.getReceipt", JSONObject().put("id", receiptId)) as? JSONObject)?.let(Parse::bill)

    /** The person settled what a scan is: this line, this batch. */
    fun confirmScan(receiptId: String, scanId: String, lineId: String, batchNo: String, exp: String, mrp: Long): JSONObject =
        api.command("receiving.confirmScan", JSONObject().put("receiptId", receiptId).put("scanId", scanId)
            .put("lineId", lineId).put("batchNo", batchNo).put("exp", exp).put("mrp", mrp))

    fun discardScan(receiptId: String, scanId: String, reason: String = "set aside on the phone"): JSONObject =
        api.command("receiving.discardScan", JSONObject().put("receiptId", receiptId).put("scanId", scanId).put("reason", reason))

    /** How many of a batch THIS phone counted (other phones' counts add to it). */
    fun setCount(receiptId: String, lineId: String, batchNo: String, qty: Int): JSONObject =
        api.command("receiving.setCount", JSONObject().put("receiptId", receiptId).put("lineId", lineId)
            .put("batchNo", batchNo).put("qty", qty))

    /** Check a line as counted. Refused with code STALE_VERSION if someone changed it
     *  since [baseVersion] was seen. */
    fun confirmLine(receiptId: String, lineId: String, baseVersion: Int): JSONObject =
        api.command("receiving.confirmLine", JSONObject().put("receiptId", receiptId).put("lineId", lineId)
            .put("baseVersion", baseVersion))

    fun summary(receiptId: String): Summary? =
        (api.query("receiving.getSummary", JSONObject().put("receiptId", receiptId)) as? JSONObject)?.let(Parse::summary)

    /** Add the bill to stock, unless it changed since [expectedVersion] was seen. */
    fun acceptGoods(receiptId: String, expectedVersion: Int): JSONObject =
        api.command("receiving.acceptGoods", JSONObject().put("receiptId", receiptId).put("expectedVersion", expectedVersion))

    /** Tell the PC this phone is on the bill (which line, how many scans not sent yet). */
    fun here(receiptId: String, lineId: String, queued: Int) {
        api.post("/receiving/presence", JSONObject().put("receiptId", receiptId).put("lineId", lineId).put("queued", queued))
    }

    fun leaving(receiptId: String) {
        api.post("/receiving/presence", JSONObject().put("receiptId", receiptId).put("leaving", true))
    }
}
