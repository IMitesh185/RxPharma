package com.rxpharma.scanner.shop

import org.json.JSONObject
import java.io.File
import java.util.Base64

/**
 * One strip read on this phone, waiting to reach the shop server. It is stamped with
 * the bill it was taken for when the photo is taken, and keeps its id for good: a scan
 * sent twice (a dropped connection) is still one scan on the server.
 */
data class QueuedScan(
    val scanId: String,
    val receiptId: String,
    val text: String,
    val readerVersion: String,
    val takenAt: String,
    val lineHint: String = "",
    val manual: Boolean = false,
    val batchNo: String = "",
    val exp: String = "",
    val mrp: Long = 0,
    val crop: ByteArray? = null,
    /** The whole photo, for the shop PC to read when this phone could not. Kept in its own file. */
    val photo: ByteArray? = null,
    val hasPhoto: Boolean = photo != null,
    /** [TARGET_RECEIVING]: a strip for a bill (POST /receiving/scans). [TARGET_STATION]: a scan for whatever
     *  the station is doing (POST /station/scan). */
    val target: String = TARGET_RECEIVING,
    /** The CaptureMeta JSON of a station scan. */
    val meta: String = "",
    /** When it was queued (ms), read back from disk. */
    val queuedAt: Long = 0,
) {
    fun body(): JSONObject = JSONObject()
        .put("scanId", scanId).put("receiptId", receiptId).put("text", text).put("readerVersion", readerVersion)
        .put("takenAt", takenAt).put("lineHint", lineHint).put("manual", manual)
        .put("batchNo", batchNo).put("exp", exp).put("mrp", mrp)
        .apply {
            crop?.let { put("crop", Base64.getEncoder().encodeToString(it)) }
            photo?.let { put("photo", Base64.getEncoder().encodeToString(it)) }
        }

    val isStation: Boolean get() = target == TARGET_STATION

    override fun equals(other: Any?): Boolean = other is QueuedScan && other.scanId == scanId
    override fun hashCode(): Int = scanId.hashCode()

    companion object {
        const val TARGET_RECEIVING = "receiving"
        const val TARGET_STATION = "station"
    }
}

/**
 * Scans not yet accepted by the shop server, kept as files so closing the app, a
 * restart or a flat battery loses none of them. Oldest first. At most [MAX_QUEUED]
 * wait at once: past that the phone asks the person to get back in range first.
 */
class Outbox(private val dir: File) {
    init {
        dir.mkdirs()
    }

    /** Held while sending, so the app and the background worker never send the same scan at once. */
    val sendLock = Any()

    @Synchronized
    fun add(scan: QueuedScan) {
        val meta = scan.copy(crop = null, photo = null).body()
            .put("hasCrop", scan.crop != null).put("hasPhoto", scan.photo != null).put("queuedAt", System.currentTimeMillis())
            .put("target", scan.target).put("meta", scan.meta)
        scan.crop?.let { write(File(dir, "${scan.scanId}.jpg"), it) }
        scan.photo?.let { write(File(dir, "${scan.scanId}.photo"), it) }
        write(File(dir, "${scan.scanId}.json"), meta.toString().toByteArray())   // last: its presence means complete
    }

    @Synchronized
    fun pending(): List<QueuedScan> = dir.listFiles { f -> f.name.endsWith(".json") }.orEmpty()
        .mapNotNull { file -> runCatching { JSONObject(file.readText()) }.getOrNull()?.let { file to it } }
        .sortedWith(compareBy({ it.second.optLong("queuedAt") }, { it.first.name }))
        .map { (_, o) ->
            val id = o.getString("scanId")
            QueuedScan(
                scanId = id, receiptId = o.optString("receiptId"), text = o.optString("text"),
                readerVersion = o.optString("readerVersion"), takenAt = o.optString("takenAt"),
                lineHint = o.optString("lineHint"), manual = o.optBoolean("manual"), batchNo = o.optString("batchNo"),
                exp = o.optString("exp"), mrp = o.optLong("mrp"),
                crop = if (o.optBoolean("hasCrop")) File(dir, "$id.jpg").takeIf { it.exists() }?.readBytes() else null,
                hasPhoto = o.optBoolean("hasPhoto"),
                target = o.optString("target").ifBlank { QueuedScan.TARGET_RECEIVING }, meta = o.optString("meta"),
                queuedAt = o.optLong("queuedAt"),
            )
        }

    /** The scan with its photo read from disk, ready to send. */
    @Synchronized
    fun loaded(scan: QueuedScan): QueuedScan =
        if (scan.hasPhoto && scan.photo == null) scan.copy(photo = File(dir, "${scan.scanId}.photo").takeIf { it.exists() }?.readBytes()) else scan

    @Synchronized
    fun count(receiptId: String? = null): Int =
        if (receiptId == null) dir.listFiles { f -> f.name.endsWith(".json") }?.size ?: 0
        else pending().count { it.receiptId == receiptId }

    fun isFull(): Boolean = count() >= MAX_QUEUED

    @Synchronized
    fun remove(scanId: String) {
        File(dir, "$scanId.json").delete()
        File(dir, "$scanId.jpg").delete()
        File(dir, "$scanId.photo").delete()
    }

    private fun write(target: File, bytes: ByteArray) {
        val tmp = File(dir, target.name + ".tmp")
        tmp.writeBytes(bytes)
        if (!tmp.renameTo(target)) {
            target.delete()
            tmp.renameTo(target)
        }
    }

    companion object {
        const val MAX_QUEUED = 30
    }
}

/** What happened to a scan the sender tried. */
sealed class SendResult {
    abstract val scan: QueuedScan

    data class Proposed(override val scan: QueuedScan, val proposal: Proposal) : SendResult()

    /** The server will not take it (e.g. the bill was already added to stock). */
    data class Refused(override val scan: QueuedScan, val message: String) : SendResult()

    /** The station took a scan sent through POST /station/scan. */
    data class Station(override val scan: QueuedScan, val answer: StationScanAnswer) : SendResult()
}

/**
 * Sends the outbox, oldest first. Stops at the first scan that cannot be delivered
 * because the server is out of reach (so order is kept) and reports how many wait.
 * A scan keeps its id however often it is retried, so it is never counted twice.
 */
class OutboxSender(
    private val outbox: Outbox,
    private val api: ShopApi,
    private val clock: () -> Long = System::currentTimeMillis,
) {

    /** Try to send everything waiting. Returns the results, and the error that stopped
     *  sending (null when the outbox is empty now). */
    fun sendAll(onResult: (SendResult) -> Unit): ShopError? = synchronized(outbox.sendLock) {
        for (queued in outbox.pending()) {
            val scan = outbox.loaded(queued)
            try {
                if (scan.isStation) {
                    val answer = api.postScan(
                        scan.scanId, text = scan.text.takeIf { it.isNotBlank() }, photo = scan.photo,
                        takenAt = scan.takenAt.takeIf { it.isNotBlank() }, meta = scan.meta.takeIf { it.isNotBlank() }?.let { JSONObject(it) },
                    )
                    outbox.remove(scan.scanId)
                    onResult(SendResult.Station(scan, answer))
                    continue
                }
                val answer = api.post("/receiving/scans", scan.body()) as JSONObject
                outbox.remove(scan.scanId)
                val proposal = answer.optJSONObject("proposal")
                onResult(
                    if (proposal != null) SendResult.Proposed(scan, Parse.proposal(proposal))
                    else SendResult.Refused(scan, "The shop PC did not say what this strip is."),
                )
            } catch (e: ShopError) {
                when {
                    e.kind == ShopError.Kind.REJECTED || e.kind == ShopError.Kind.NOT_ALLOWED -> {
                        outbox.remove(scan.scanId)        // it will never be accepted; tell the person
                        onResult(SendResult.Refused(scan, e.message ?: "The shop PC refused this scan."))
                    }
                    e.isStationIdle && scan.isStation && clock() - scan.queuedAt > STATION_IDLE_TTL_MS -> {
                        // the sale or bill it was for is long gone; sending it into the next one would be wrong
                        outbox.remove(scan.scanId)
                        onResult(SendResult.Refused(scan, "The shop PC was idle for too long. Scan the strip again."))
                    }
                    else -> return@synchronized e         // out of reach / busy / idle / unpaired: keep it, try later
                }
            }
        }
        null
    }

    companion object {
        /** How long a counter scan is kept for a station that answers "idle". */
        const val STATION_IDLE_TTL_MS = 2 * 60_000L
    }
}
