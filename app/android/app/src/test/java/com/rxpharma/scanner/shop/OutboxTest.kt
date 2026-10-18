package com.rxpharma.scanner.shop

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class OutboxTest {
    @get:Rule
    val tmp = TemporaryFolder()

    private fun rx(id: String, photo: ByteArray? = ByteArray(10)) = QueuedPrescription(
        prescriptionId = id, saleId = "sale-1", billNo = "", takenAt = "2026-10-09T00:00:00Z", photo = photo,
    )

    @Test
    fun aPhotoStaysOnDiskAndIsLoadedWhenSending() {
        val outbox = Outbox(tmp.newFolder("o"))
        val jpeg = ByteArray(5000) { it.toByte() }
        outbox.add(rx("rx-00000001", jpeg))
        val waiting = outbox.pending().single()
        assertTrue(waiting.hasPhoto)
        assertNull("photos stay on disk until the photo is sent", waiting.photo)
        assertArrayEquals(jpeg, outbox.loaded(waiting).photo)
        assertTrue(outbox.loaded(waiting).body().optString("photo").isNotBlank())
        assertTrue(waiting.body().optString("photo").isEmpty())
    }

    @Test
    fun removingAPhotoRemovesItsFiles() {
        val dir = tmp.newFolder("o")
        val outbox = Outbox(dir)
        outbox.add(rx("rx-00000002"))
        outbox.remove("rx-00000002")
        assertEquals(0, outbox.count())
        assertEquals(emptyList<String>(), dir.list()!!.toList())
    }

    @Test
    fun addingTheSameIdTwiceKeepsOnePhoto() {
        val outbox = Outbox(tmp.newFolder("o"))
        outbox.add(rx("rx-00000004"))
        outbox.add(rx("rx-00000004"))
        assertEquals(1, outbox.count())
    }

    @Test
    fun theQueueFillsAtTheLimit() {
        val outbox = Outbox(tmp.newFolder("o"))
        repeat(Outbox.MAX_QUEUED - 1) { outbox.add(rx("rx-%08d".format(it))) }
        assertFalse(outbox.isFull())
        outbox.add(rx("rx-99999999"))
        assertTrue(outbox.isFull())
        outbox.remove("rx-99999999")
        assertFalse(outbox.isFull())
    }

    @Test
    fun anUnfinishedWriteIsNotASavedPhoto() {
        val dir = tmp.newFolder("o")
        val outbox = Outbox(dir)
        File(dir, "rx-00000003.photo").writeBytes(ByteArray(10))        // the crash came before the .json
        assertEquals(0, outbox.count())
        assertTrue(outbox.pending().isEmpty())
    }

    @Test
    fun photosComeBackOldestFirst() {
        val outbox = Outbox(tmp.newFolder("o"))
        outbox.add(rx("rx-bbbbbbbb"))
        Thread.sleep(5)
        outbox.add(rx("rx-aaaaaaaa"))
        assertEquals(listOf("rx-bbbbbbbb", "rx-aaaaaaaa"), outbox.pending().map { it.prescriptionId })
    }

    @Test
    fun scansQueuedByAnOlderAppAreClearedOut() {
        val dir = tmp.newFolder("o")
        File(dir, "scan-0001.json").writeText("""{"scanId":"scan-0001","receiptId":"r1"}""")
        File(dir, "scan-0001.photo").writeBytes(ByteArray(10))
        val outbox = Outbox(dir)
        assertEquals(0, outbox.count())
        assertEquals(emptyList<String>(), dir.list()!!.toList())
    }
}
