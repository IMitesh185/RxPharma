package com.rxpharma.scanner.ui

import com.rxpharma.scanner.shop.MatSlot
import com.rxpharma.scanner.shop.MatStatus
import com.rxpharma.scanner.shop.ShopError
import com.rxpharma.scanner.shop.SlotChip
import kotlin.math.roundToInt

/** The words the counter and mat screens use, kept apart from the screens so they can be tested. */
object StationText {
    const val NOT_RECEIVING = "The shop PC is not receiving a bill. Open a bill in Receiving on the PC first."
    const val GLARE_NOTE = "Glare in every photo. Tilt the strip, or use the polariser film."

    fun retake(advice: String?, allGlared: Boolean): String =
        (advice ?: "Hold the strip flat, 10-15 cm away, with the printing filling the picture.") +
            if (allGlared) " $GLARE_NOTE" else ""

    /** Why a mat photo is waiting (it is kept and sent when this clears). */
    fun uploadWaiting(error: ShopError, waiting: Int): String {
        val photos = if (waiting == 1) "photo is" else "photos are"
        return when {
            error.isStationIdle -> "The shop PC is not receiving a bill right now. $waiting $photos kept on this phone and will be sent when it is."
            else -> "${error.message} $waiting $photos kept on this phone and will be sent when the shop PC is in reach."
        }
    }

    fun accepted(markersFound: Int, textPx: Double): String =
        "Sent. The shop PC found $markersFound markers (text ${textPx.roundToInt()} px high) and is reading the slots..."

    fun refused(message: String, markers: Boolean, found: List<Int>): String =
        if (markers) {
            "The shop PC could not see all four corner markers" +
                (if (found.isNotEmpty()) " (found ${found.joinToString()})" else "") +
                ". Hold the phone higher so the whole mat shows, keep the markers clear, then take it again."
        } else {
            "The shop PC did not take the photo: $message"
        }

    /** One line for a slot chip: its state and, when known, the bill line it matched. */
    fun slotLine(slot: MatSlot): String {
        val chip = slot.chip()
        val what = listOf(slot.medName, slot.batchNo.takeIf { it.isNotBlank() }?.let { "batch $it" }).filterNotNull().filter { it.isNotBlank() }
        return "${slot.slot}: ${chip.label}" + if (what.isNotEmpty()) " · ${what.joinToString(" · ")}" else ""
    }

    /** "3 matched, 1 check, 2 pending" for the top of the results. */
    fun summary(status: MatStatus): String {
        val counts = status.slots.groupingBy { it.chip() }.eachCount()
        val parts = SlotChip.entries.mapNotNull { chip -> counts[chip]?.let { "$it ${chip.label}" } }
        return if (parts.isEmpty()) "No slots yet" else parts.joinToString(", ")
    }
}
