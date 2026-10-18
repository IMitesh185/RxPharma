package com.rxpharma.scanner.shop

import org.json.JSONObject
import java.util.Base64
import java.util.UUID

/** The shop PC's answer to a prescription photo. [replayed] is true when it already had this id. */
data class PrescriptionAnswer(val prescriptionId: String, val billNo: String, val replayed: Boolean)

/**
 * One prescription photo waiting to reach the shop server. It keeps its id for good: a photo
 * sent twice (a dropped connection) is still one photo on the server. The photo is only
 * stored, never read.
 */
data class QueuedPrescription(
    val prescriptionId: String,
    /** The sale the PC screen was on, or "" when it was not on a bill. */
    val saleId: String,
    /** A bill number typed by the person, or "". */
    val billNo: String,
    val takenAt: String,
    val note: String = "",
    /** The JPEG. Kept in its own file while it waits. */
    val photo: ByteArray? = null,
    val hasPhoto: Boolean = photo != null,
    /** When it was queued (ms), read back from disk. */
    val queuedAt: Long = 0,
) {
    fun body(): JSONObject = JSONObject()
        .put("prescriptionId", prescriptionId).put("takenAt", takenAt)
        .apply {
            if (saleId.isNotBlank()) put("saleId", saleId)
            if (billNo.isNotBlank()) put("billNo", billNo)
            if (note.isNotBlank()) put("note", note)
            photo?.let { put("photo", Base64.getEncoder().encodeToString(it)) }
        }

    override fun equals(other: Any?): Boolean = other is QueuedPrescription && other.prescriptionId == prescriptionId
    override fun hashCode(): Int = prescriptionId.hashCode()
}

object PrescriptionRules {
    const val NOTE_MAX = 200
    const val PHOTO_MAX_BYTES = 4 * 1024 * 1024
    private val ID = Regex("^[A-Za-z0-9-]{8,64}$")

    const val NEED_BILL = "The shop PC is not on a bill. Type the bill number to attach this prescription to."

    /** A new id for one photo. Keep it for every retry of that photo. */
    fun newId(): String = UUID.randomUUID().toString()

    fun isValidId(id: String): Boolean = ID.matches(id)

    /** Why this cannot be attached yet, in plain words; null when it can. One of sale or bill number is needed. */
    fun problem(saleId: String, billNo: String): String? =
        if (saleId.isBlank() && billNo.isBlank()) NEED_BILL else null

    fun cleanNote(note: String): String = note.trim().take(NOTE_MAX)
}

/** Sizes for the photo that goes up: legible, but far under the server's 4 MB limit. */
object PrescriptionPhoto {
    const val LONG_SIDE = 2400
    const val TARGET_BYTES = 2_500_000
    val QUALITIES = intArrayOf(88, 80, 70, 60, 50)

    /** The size to scale a [width] x [height] picture to so its long side is at most [LONG_SIDE]. */
    fun scaledSize(width: Int, height: Int, longSide: Int = LONG_SIDE): Pair<Int, Int> {
        val longest = maxOf(width, height)
        if (longest <= longSide) return width to height
        val factor = longSide.toDouble() / longest
        return maxOf(1, Math.round(width * factor).toInt()) to maxOf(1, Math.round(height * factor).toInt())
    }

    /** Power-of-two decode step that still leaves the long side at or above [LONG_SIDE]. */
    fun sampleSize(width: Int, height: Int, longSide: Int = LONG_SIDE): Int {
        var sample = 1
        var longest = maxOf(width, height)
        while (longest / 2 >= longSide) {
            sample *= 2
            longest /= 2
        }
        return sample
    }
}
