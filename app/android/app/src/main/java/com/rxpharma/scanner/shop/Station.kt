package com.rxpharma.scanner.shop

import org.json.JSONArray
import org.json.JSONObject

/** What the shop PC screen this phone is bound to is doing. */
enum class StationMode(val wire: String) {
    IDLE("idle"), COUNTER("counter"), RECEIVING("receiving");

    companion object {
        fun of(wire: String?): StationMode = entries.firstOrNull { it.wire == wire } ?: IDLE
    }
}

data class StationState(
    val station: String, val name: String, val mode: StationMode, val saleId: String, val receiptId: String,
    val active: Boolean, val updatedAt: String, val phones: Int,
) {
    /** A station that has not been heard from (active = false) is idle whatever it last said. */
    val effectiveMode: StationMode get() = if (active) mode else StationMode.IDLE

    /** Short words for the banner. */
    fun label(): String = when (effectiveMode) {
        StationMode.COUNTER -> "Counter" + name.takeIf { it.isNotBlank() }?.let { " · $it" }.orEmpty()
        StationMode.RECEIVING -> "Receiving bill" + name.takeIf { it.isNotBlank() }?.let { " · $it" }.orEmpty()
        StationMode.IDLE -> "Idle"
    }
}

/** What the shop PC made of a strip scanned at the counter (the `/strip/read` answer). */
data class CounterResult(
    val verdict: String, val reason: String, val medId: String, val medName: String, val medVerified: Boolean,
    val batchId: String, val batchNo: String, val expiryAgrees: String, val score: Double,
    val readBatch: String, val readExp: String, val readMfg: String, val readMrp: String, val rawText: String,
    val source: String, val batchOptions: List<String>,
) {
    enum class Outcome { CONFIDENT, CHECK, UNMATCHED }

    /** How sure the PC is: confident may pass, check/ambiguous need a look, anything else did not match. */
    val outcome: Outcome
        get() = when (verdict) {
            "confident" -> Outcome.CONFIDENT
            "check", "ambiguous" -> Outcome.CHECK
            else -> Outcome.UNMATCHED
        }

    /** One short line for the counter screen. */
    fun summary(): String {
        val med = medName.ifBlank { "Unknown medicine" }
        val batch = batchNo.ifBlank { readBatch }.takeIf { it.isNotBlank() }?.let { "batch $it" } ?: "no batch read"
        return when (outcome) {
            Outcome.CONFIDENT -> "$med · $batch · OK"
            Outcome.CHECK -> "$med · $batch · check: ${reason.ifBlank { verdict }}"
            Outcome.UNMATCHED -> "$med · $batch · not matched: ${reason.ifBlank { "unknown" }}"
        }
    }
}

/** The answer to POST /station/scan: a counter result, or (receiving) where the scan landed. */
data class StationScanAnswer(
    val scanId: String, val mode: String, val duplicate: Boolean, val replayed: Boolean, val counter: CounterResult?,
    val receiptId: String, val proposal: Proposal?, val status: String,
)

/** 202 from POST /station/scan-mat. */
data class MatAccepted(
    val matId: String, val layout: String, val slots: Int, val found: List<Int>, val pxPerMm: Double, val textPx: Double,
    val warnings: List<String>, val state: String,
)

data class MatSlot(
    val slot: Int, val attempt: Int, val state: String, val scanId: String, val text: String, val verdict: String,
    val lineId: String, val medName: String, val batchNo: String, val exp: String, val reason: String,
    val flags: List<String>, val duplicateOf: Int?, val status: String,
) {
    fun chip(): SlotChip = when (state) {
        "empty" -> SlotChip.EMPTY
        "unreadable" -> SlotChip.UNREAD
        "read" -> when (verdict) {
            "match" -> SlotChip.MATCHED
            "check", "ambiguous" -> SlotChip.CHECK
            "not_on_bill", "unmatched" -> SlotChip.NOT_ON_BILL
            "unread" -> SlotChip.UNREAD
            else -> SlotChip.PENDING
        }
        else -> SlotChip.PENDING
    }
}

/** What a slot shows on the phone. The phone only shows; confirming happens on the PC. */
enum class SlotChip(val label: String) {
    PENDING("pending"), MATCHED("matched"), CHECK("check"), NOT_ON_BILL("not on bill"), UNREAD("unread"), EMPTY("empty"),
}

data class MatSummary(val total: Int, val read: Int, val matched: Int, val check: Int, val unmatched: Int, val empty: Int, val unreadable: Int)

data class MatStatus(
    val matId: String, val layout: String, val receiptId: String, val state: String, val pxPerMm: Double, val textPx: Double,
    val warnings: List<String>, val slots: List<MatSlot>, val summary: MatSummary,
) {
    val done: Boolean get() = state == "done"
    fun slot(n: Int): MatSlot? = slots.firstOrNull { it.slot == n }
}

private fun JSONArray?.strs(): List<String> = this?.let { a -> (0 until a.length()).map { a.optString(it) } }.orEmpty()
private fun JSONArray?.ints(): List<Int> = this?.let { a -> (0 until a.length()).map { a.optInt(it) } }.orEmpty()
private fun JSONArray?.objs(): List<JSONObject> = this?.let { a -> (0 until a.length()).mapNotNull { a.optJSONObject(it) } }.orEmpty()

fun Parse.station(o: JSONObject): StationState = StationState(
    station = o.optString("station"), name = o.optString("name"), mode = StationMode.of(o.optString("mode")),
    saleId = o.optString("saleId"), receiptId = o.optString("receiptId"), active = o.optBoolean("active"),
    updatedAt = o.optString("updatedAt"), phones = o.optInt("phones"),
)

fun Parse.counterResult(o: JSONObject): CounterResult {
    val read = o.optJSONObject("read") ?: JSONObject()
    val options = o.optJSONArray("batchOptions")?.let { a ->
        (0 until a.length()).map { i -> a.optJSONObject(i)?.optString("batchNo") ?: a.optString(i) }
    }.orEmpty()
    return CounterResult(
        verdict = o.optString("verdict"), reason = o.optString("reason"), medId = o.optString("medId"),
        medName = o.optString("medName"), medVerified = o.optBoolean("medVerified"), batchId = o.optString("batchId"),
        batchNo = o.optString("batchNo"), expiryAgrees = o.optString("expiryAgrees"), score = o.optDouble("score", 0.0),
        readBatch = read.optString("batch"), readExp = read.optString("exp"), readMfg = read.optString("mfg"),
        readMrp = read.optString("mrp"), rawText = o.optString("rawText"), source = o.optString("source"),
        batchOptions = options,
    )
}

fun Parse.stationAnswer(o: JSONObject): StationScanAnswer = StationScanAnswer(
    scanId = o.optString("scanId"), mode = o.optString("mode"), duplicate = o.optBoolean("duplicate"),
    replayed = o.optBoolean("replayed"), counter = o.optJSONObject("result")?.let { Parse.counterResult(it) },
    receiptId = o.optString("receiptId"), proposal = o.optJSONObject("proposal")?.let { Parse.proposal(it) },
    status = o.optString("status"),
)

fun Parse.matAccepted(o: JSONObject): MatAccepted = MatAccepted(
    matId = o.optString("matId"), layout = o.optString("layout"), slots = o.optInt("slots"), found = o.optJSONArray("found").ints(),
    pxPerMm = o.optDouble("pxPerMm", 0.0), textPx = o.optDouble("textPx", 0.0), warnings = o.optJSONArray("warnings").strs(),
    state = o.optString("state"),
)

fun Parse.matStatus(o: JSONObject): MatStatus {
    val s = o.optJSONObject("summary") ?: JSONObject()
    return MatStatus(
        matId = o.optString("matId"), layout = o.optString("layout"), receiptId = o.optString("receiptId"),
        state = o.optString("state"), pxPerMm = o.optDouble("pxPerMm", 0.0), textPx = o.optDouble("textPx", 0.0),
        warnings = o.optJSONArray("warnings").strs(),
        slots = o.optJSONArray("slots").objs().map {
            MatSlot(
                slot = it.optInt("slot"), attempt = it.optInt("attempt"), state = it.optString("state"),
                scanId = it.optString("scanId"), text = it.optString("text"), verdict = it.optString("verdict"),
                lineId = it.optString("lineId"), medName = it.optString("medName"), batchNo = it.optString("batchNo"),
                exp = it.optString("exp"), reason = it.optString("reason"), flags = it.optJSONArray("flags").strs(),
                duplicateOf = if (it.isNull("duplicateOf") || !it.has("duplicateOf")) null else it.optInt("duplicateOf"),
                status = it.optString("status"),
            )
        },
        summary = MatSummary(s.optInt("total"), s.optInt("read"), s.optInt("matched"), s.optInt("check"),
            s.optInt("unmatched"), s.optInt("empty"), s.optInt("unreadable")),
    )
}
