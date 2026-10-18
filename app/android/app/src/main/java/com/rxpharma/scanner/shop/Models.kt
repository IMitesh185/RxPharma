package com.rxpharma.scanner.shop

import org.json.JSONArray
import org.json.JSONObject

/** A receiving bill that is still open on the shop server. */
data class OpenBill(
    val receiptId: String, val invoiceNo: String, val distributor: String, val date: String,
    val lineCount: Int, val checkedCount: Int,
)

data class LineBatch(val batchNo: String, val exp: String, val mrp: Long, val receivedQty: Int)

data class BillLine(
    val lineId: String, val medId: String, val medName: String, val orderedQty: Int,
    val batchNo: String, val exp: String, val mrp: Long, val verified: Boolean, val receivedQty: Int,
    val version: Int, val batches: List<LineBatch>,
)

/** What a scan most likely is, as the server proposed it (or as a person settled it). */
data class Scan(
    val scanId: String, val lineId: String, val deviceId: String, val status: String, val verdict: String,
    val reason: String, val flags: List<String>, val choices: List<String>, val medName: String,
    val batchNo: String, val exp: String, val mrp: Long, val confirmed: LineBatch?, val elsewhere: Elsewhere?,
)

/** Another open bill the scanned strip probably belongs to. */
data class Elsewhere(val receiptId: String, val invoiceNo: String, val distributor: String, val lineId: String, val medName: String)

data class Count(val lineId: String, val batchKey: String, val deviceId: String, val qty: Int)

data class Bill(
    val receiptId: String, val invoiceNo: String, val distributor: String, val status: String, val version: Int,
    val lines: List<BillLine>, val scans: List<Scan>, val counts: List<Count>, val recount: Set<String>,
) {
    fun line(lineId: String): BillLine? = lines.firstOrNull { it.lineId == lineId }

    /** Batches a line may be counted in: confirmed from scans, then as billed. */
    fun batchesFor(lineId: String): List<LineBatch> {
        val line = line(lineId) ?: return emptyList()
        val seen = LinkedHashMap<String, LineBatch>()
        scans.filter { it.lineId == lineId && it.status == "confirmed" }.mapNotNull { it.confirmed }
            .forEach { seen.putIfAbsent(batchKey(it.batchNo), it) }
        if (line.batchNo.isNotBlank()) seen.putIfAbsent(batchKey(line.batchNo), LineBatch(line.batchNo, line.exp, line.mrp, 0))
        return seen.values.toList()
    }

    fun myCount(lineId: String, batchNo: String, deviceId: String): Int? =
        counts.firstOrNull { it.lineId == lineId && it.batchKey == batchKey(batchNo) && it.deviceId == deviceId }?.qty

    fun totalCounted(lineId: String): Int = counts.filter { it.lineId == lineId }.sumOf { it.qty }

    val undecided: List<Scan> get() = scans.filter { it.status == "proposed" }
}

data class Summary(
    val lines: Int, val checked: Int, val notChecked: Int, val recount: Int, val undecidedScans: Int,
    val short: List<String>, val over: List<String>, val batchDiffers: List<String>, val ready: Boolean, val status: String,
)

/** What the server proposed for a scan just sent. */
data class Proposal(
    val verdict: String, val reason: String, val lineId: String, val medName: String, val batchNo: String,
    val exp: String, val mrp: Long, val flags: List<String>, val choices: List<String>, val elsewhere: Elsewhere?,
    val nearBatch: String = "",
)

/** The letters and digits of a batch number, as the server compares them. */
fun batchKey(batchNo: String): String = batchNo.uppercase().filter { it.isLetterOrDigit() }

private fun JSONArray?.strings(): List<String> = this?.let { a -> (0 until a.length()).map { a.optString(it) } }.orEmpty()

private fun JSONArray?.objects(): List<JSONObject> = this?.let { a -> (0 until a.length()).mapNotNull { a.optJSONObject(it) } }.orEmpty()

private fun lineBatch(o: JSONObject?): LineBatch? = o?.let {
    LineBatch(it.optString("batchNo"), it.optString("exp"), it.optLong("mrp"), it.optInt("receivedQty"))
}

private fun elsewhere(o: JSONObject?): Elsewhere? = o?.let {
    Elsewhere(it.optString("receiptId"), it.optString("invoiceNo"), it.optString("distributor"), it.optString("lineId"), it.optString("medName"))
}

object Parse {
    fun openBills(value: Any?): List<OpenBill> = ShopApi.array(value).let { a -> (0 until a.length()).map { a.getJSONObject(it) } }.map {
        OpenBill(it.optString("receiptId"), it.optString("invoiceNo"), it.optString("distributor"), it.optString("date"),
            it.optInt("lineCount"), it.optInt("checkedCount"))
    }

    fun bill(o: JSONObject): Bill {
        val invoice = o.optJSONObject("invoice") ?: JSONObject()
        return Bill(
            receiptId = o.optString("receiptId"), invoiceNo = invoice.optString("invoiceNo"),
            distributor = invoice.optString("distributor"), status = o.optString("status"), version = o.optInt("version"),
            lines = invoice.optJSONArray("lines").objects().map {
                BillLine(it.optString("lineId"), it.optString("medId"), it.optString("medName"), it.optInt("orderedQty"),
                    it.optString("batchNo"), it.optString("exp"), it.optLong("mrp"), it.optBoolean("verified"),
                    it.optInt("receivedQty"), it.optInt("version"), it.optJSONArray("batches").objects().mapNotNull { b -> lineBatch(b) })
            },
            scans = o.optJSONArray("scans").objects().map { scan(it) },
            counts = o.optJSONArray("counts").objects().map {
                Count(it.optString("lineId"), it.optString("batchNo"), it.optString("deviceId"), it.optInt("qty"))
            },
            recount = o.optJSONArray("recount").strings().toSet(),
        )
    }

    fun scan(it: JSONObject): Scan = Scan(
        it.optString("scanId"), it.optString("lineId"), it.optString("deviceId"), it.optString("status"),
        it.optString("verdict"), it.optString("reason"), it.optJSONArray("flags").strings(),
        it.optJSONArray("choices").strings(), it.optString("medName"), it.optString("batchNo"), it.optString("exp"),
        it.optLong("mrp"), lineBatch(it.optJSONObject("confirmed")), elsewhere(it.optJSONObject("elsewhere")),
    )

    fun proposal(o: JSONObject): Proposal = Proposal(
        o.optString("verdict"), o.optString("reason"), o.optString("lineId"), o.optString("medName"),
        o.optString("batchNo"), o.optString("exp"), o.optLong("mrp"), o.optJSONArray("flags").strings(),
        o.optJSONArray("choices").strings(), elsewhere(o.optJSONObject("elsewhere")), o.optString("nearBatch"),
    )

    fun summary(o: JSONObject): Summary {
        fun names(key: String) = o.optJSONArray(key).objects().map { it.optString("medName") }
        return Summary(o.optInt("lines"), o.optInt("checked"), o.optInt("notChecked"), o.optInt("recount"),
            o.optInt("undecidedScans"), names("short"), names("over"), names("batchDiffers"), o.optBoolean("ready"),
            o.optString("status"))
    }
}

/** Plain words for the reasons a scan needs a look (server flag names). */
val FLAG_TEXT = mapOf(
    "batch_differs" to "batch differs from the bill", "expiry_differs" to "expiry differs from the bill",
    "mrp_differs" to "MRP differs from the bill", "expired" to "EXPIRED", "line_unlinked" to "bill line not linked yet",
    "batch_unread" to "batch not read", "expiry_unread" to "expiry not read",
)
