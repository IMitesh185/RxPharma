package com.rxpharma.scanner.shop

import org.json.JSONObject
import java.io.File

/**
 * Prescription photos not yet accepted by the shop server, kept as files so closing the app,
 * a restart or a flat battery loses none of them. Oldest first. At most [MAX_QUEUED] wait at
 * once: past that the phone asks the person to get back in range first.
 */
class Outbox(private val dir: File) {
    init {
        dir.mkdirs()
        dropLeftoversFromOlderApp()
    }

    /** Held while sending, so the app and the background worker never send the same photo at once. */
    val sendLock = Any()

    /** Adding the same id again replaces it: one photo, however often the button is pressed. */
    @Synchronized
    fun add(item: QueuedPrescription) {
        val meta = item.copy(photo = null).body().put("hasPhoto", item.photo != null).put("queuedAt", System.currentTimeMillis())
        item.photo?.let { write(File(dir, "${item.prescriptionId}.photo"), it) }
        write(File(dir, "${item.prescriptionId}.json"), meta.toString().toByteArray())   // last: its presence means complete
    }

    @Synchronized
    fun pending(): List<QueuedPrescription> = dir.listFiles { f -> f.name.endsWith(".json") }.orEmpty()
        .mapNotNull { file -> runCatching { JSONObject(file.readText()) }.getOrNull()?.let { file to it } }
        .sortedWith(compareBy({ it.second.optLong("queuedAt") }, { it.first.name }))
        .map { (_, o) ->
            QueuedPrescription(
                prescriptionId = o.getString("prescriptionId"), saleId = o.optString("saleId"), billNo = o.optString("billNo"),
                takenAt = o.optString("takenAt"), note = o.optString("note"), hasPhoto = o.optBoolean("hasPhoto"),
                queuedAt = o.optLong("queuedAt"),
            )
        }

    /** The item with its photo read from disk, ready to send. */
    @Synchronized
    fun loaded(item: QueuedPrescription): QueuedPrescription =
        if (item.hasPhoto && item.photo == null) {
            item.copy(photo = File(dir, "${item.prescriptionId}.photo").takeIf { it.exists() }?.readBytes())
        } else item

    @Synchronized
    fun count(): Int = dir.listFiles { f -> f.name.endsWith(".json") }?.size ?: 0

    fun isFull(): Boolean = count() >= MAX_QUEUED

    @Synchronized
    fun remove(prescriptionId: String) {
        File(dir, "$prescriptionId.json").delete()
        File(dir, "$prescriptionId.photo").delete()
    }

    /** Strip scans queued by an earlier version of the app can never be sent now: clear them out. */
    private fun dropLeftoversFromOlderApp() {
        dir.listFiles().orEmpty().forEach { f ->
            val old = when {
                f.name.endsWith(".json") -> runCatching { JSONObject(f.readText()).optString("prescriptionId").isBlank() }.getOrDefault(true)
                else -> false
            }
            if (old) {
                val id = f.name.removeSuffix(".json")
                f.delete()
                File(dir, "$id.jpg").delete()
                File(dir, "$id.photo").delete()
            }
        }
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
        const val MAX_QUEUED = 20
    }
}

/** What happened to a photo the sender tried. */
sealed class SendResult {
    abstract val item: QueuedPrescription

    /** The shop PC has it. [PrescriptionAnswer.billNo] is the bill it is attached to. */
    data class Attached(override val item: QueuedPrescription, val answer: PrescriptionAnswer) : SendResult()

    /** The shop PC will not take it (no bill named, a bad photo, not allowed). It is not kept. */
    data class Refused(override val item: QueuedPrescription, val message: String) : SendResult()
}

/**
 * Sends the outbox, oldest first. Stops at the first photo that cannot be delivered because
 * the server is out of reach (so order is kept) and reports why. A photo keeps its id however
 * often it is retried, so it is never counted twice.
 */
class OutboxSender(
    private val outbox: Outbox,
    private val api: ShopApi,
) {

    /** Try to send everything waiting. Returns the error that stopped sending (null when the outbox is empty now). */
    fun sendAll(onResult: (SendResult) -> Unit): ShopError? = synchronized(outbox.sendLock) {
        for (queued in outbox.pending()) {
            val item = outbox.loaded(queued)
            try {
                val answer = api.postPrescription(item)
                outbox.remove(item.prescriptionId)
                onResult(SendResult.Attached(item.copy(photo = null), answer))
            } catch (e: ShopError) {
                if (e.neverAccepted) {
                    outbox.remove(item.prescriptionId)        // it will never be accepted; tell the person
                    onResult(SendResult.Refused(item.copy(photo = null), e.message ?: "The shop PC did not take this photo."))
                } else {
                    return@synchronized e                     // out of reach / busy / unpaired: keep it, try later
                }
            }
        }
        null
    }
}
