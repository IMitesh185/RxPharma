package com.rxpharma.scanner.mat

import com.rxpharma.scanner.shop.MatAccepted
import com.rxpharma.scanner.shop.ShopApi
import com.rxpharma.scanner.shop.ShopError
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID

/** A photo of a mat that has not reached the shop PC yet. */
data class PendingMat(
    val id: String, val matId: String, val layout: String, val only: List<Int>, val meta: String, val createdAt: Long,
)

/**
 * Mat photos waiting to be uploaded, kept as files (the app's cache folder) so a dropped Wi-Fi connection
 * never costs a photo: it stays until the shop PC has taken it, or has said it can never use it.
 */
class MatOutbox(private val dir: File, private val clock: () -> Long = System::currentTimeMillis) {
    init {
        dir.mkdirs()
    }

    val sendLock = Any()
    private var seq = 0

    @Synchronized
    fun add(matId: String, layout: String, only: List<Int>, metaJson: String, jpeg: ByteArray): PendingMat {
        val now = clock()
        val id = "%013d-%04d-%s".format(now, seq++ % 10_000, UUID.randomUUID().toString().take(6))
        val pending = PendingMat(id, matId, layout, only, metaJson, now)
        write(File(dir, "$id.jpg"), jpeg)
        val json = JSONObject().put("matId", matId).put("layout", layout).put("only", JSONArray(only))
            .put("meta", metaJson).put("createdAt", now)
        write(File(dir, "$id.json"), json.toString().toByteArray())     // last: its presence means complete
        return pending
    }

    @Synchronized
    fun pending(): List<PendingMat> = dir.listFiles { f -> f.name.endsWith(".json") }.orEmpty().sortedBy { it.name }.mapNotNull { file ->
        runCatching {
            val o = JSONObject(file.readText())
            val only = o.optJSONArray("only")?.let { a -> (0 until a.length()).map { a.getInt(it) } }.orEmpty()
            PendingMat(file.name.removeSuffix(".json"), o.getString("matId"), o.getString("layout"), only, o.optString("meta"), o.optLong("createdAt"))
        }.getOrNull()
    }

    @Synchronized
    fun jpeg(p: PendingMat): ByteArray? = File(dir, "${p.id}.jpg").takeIf { it.exists() }?.readBytes()

    @Synchronized
    fun count(): Int = dir.listFiles { f -> f.name.endsWith(".json") }?.size ?: 0

    @Synchronized
    fun remove(p: PendingMat) {
        File(dir, "${p.id}.json").delete()
        File(dir, "${p.id}.jpg").delete()
    }

    private fun write(target: File, bytes: ByteArray) {
        val tmp = File(dir, target.name + ".tmp")
        tmp.writeBytes(bytes)
        if (!tmp.renameTo(target)) {
            target.delete()
            tmp.renameTo(target)
        }
    }
}

sealed class MatUploadResult {
    abstract val pending: PendingMat

    data class Accepted(override val pending: PendingMat, val answer: MatAccepted) : MatUploadResult()

    /** The shop PC will not take this photo (corner markers not visible, too large...): it was dropped, retake it. */
    data class Refused(override val pending: PendingMat, val message: String, val markers: Boolean, val found: List<Int>) : MatUploadResult()
}

/**
 * Uploads the waiting mat photos, oldest first. A photo leaves the outbox only once the shop PC has accepted it
 * or refused it for good (422 / 403 / 413). Anything else - out of reach, busy, the station idle - stops the run and
 * leaves the photo for the next try.
 */
class MatUploader(private val outbox: MatOutbox, private val api: ShopApi) {

    /** Returns the error that stopped the run, or null when nothing is left waiting. */
    fun sendAll(onResult: (MatUploadResult) -> Unit): ShopError? = synchronized(outbox.sendLock) {
        for (p in outbox.pending()) {
            val jpeg = outbox.jpeg(p)
            if (jpeg == null) {
                outbox.remove(p)
                continue
            }
            try {
                val meta = p.meta.takeIf { it.isNotBlank() }?.let { JSONObject(it) }
                val answer = api.postMat(p.matId, p.layout, jpeg, p.only, wait = false, meta = meta)
                outbox.remove(p)
                onResult(MatUploadResult.Accepted(p, answer))
            } catch (e: ShopError) {
                when {
                    e.isMatMarkers -> {
                        outbox.remove(p)
                        onResult(MatUploadResult.Refused(p, e.message ?: "The corner markers were not all visible.", true, e.foundMarkers))
                    }
                    e.kind == ShopError.Kind.REJECTED || e.kind == ShopError.Kind.NOT_ALLOWED || e.status == 413 -> {
                        outbox.remove(p)
                        onResult(MatUploadResult.Refused(p, e.message ?: "The shop PC refused this photo.", false, emptyList()))
                    }
                    else -> return@synchronized e
                }
            }
        }
        null
    }
}
