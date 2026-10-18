package com.rxpharma.scanner.ui

import com.rxpharma.scanner.shop.ShopError
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class StationTextTest {
    @Test
    fun aRetakeNoteAddsTheGlareAdviceOnlyWhenEveryShotWasGlared() {
        assertTrue(StationText.retake("Blurred.", true).contains("polariser"))
        assertFalse(StationText.retake("Blurred.", false).contains("polariser"))
        assertTrue(StationText.retake(null, false).contains("10-15 cm"))
    }

    @Test
    fun aWaitingPhotoSaysWhyAndThatItIsKept() {
        val idle = ShopError(ShopError.Kind.FAILED, "idle", code = "STATION_IDLE")
        val text = StationText.uploadWaiting(idle, 1)
        assertTrue(text, text.contains("not receiving") && text.contains("1 photo is kept"))
        val away = ShopError(ShopError.Kind.UNREACHABLE, "Can't reach the shop PC.")
        val more = StationText.uploadWaiting(away, 3)
        assertTrue(more, more.startsWith("Can't reach the shop PC.") && more.contains("3 photos are kept"))
    }

    @Test
    fun theAcceptedAndRefusedMessagesAreSpecific() {
        assertEquals("Sent. The shop PC found 4 markers (text 28 px high) and is reading the slots...", StationText.accepted(4, 28.4))
        assertTrue(StationText.refused("x", true, emptyList()).contains("four corner markers"))
        assertFalse(StationText.refused("x", true, emptyList()).contains("found"))
        assertEquals("The shop PC did not take the photo: too big", StationText.refused("too big", false, emptyList()))
    }
}
