package com.rxpharma.scanner.shop

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class OutboxTest {
    @get:Rule
    val tmp = TemporaryFolder()

    private fun scan(id: String, photo: ByteArray? = null, crop: ByteArray? = null) = QueuedScan(
        scanId = id, receiptId = "r1", text = if (photo == null) "B.No. X1" else "", readerVersion = "t",
        takenAt = "2026-10-09T00:00:00Z", crop = crop, photo = photo,
    )

    @Test
    fun aPhotoScanKeepsItsPhotoOnDiskAndLoadsItWhenSending() {
        val outbox = Outbox(tmp.newFolder("o"))
        val jpeg = ByteArray(5000) { it.toByte() }
        outbox.add(scan("scan-0001", photo = jpeg))
        val waiting = outbox.pending().single()
        assertTrue(waiting.hasPhoto)
        assertNull("photos stay on disk until the scan is sent", waiting.photo)
        assertArrayEquals(jpeg, outbox.loaded(waiting).photo)
        assertNotNull(outbox.loaded(waiting).body().optString("photo").takeIf { it.isNotBlank() })
        assertTrue(waiting.body().optString("photo").isEmpty())
    }

    @Test
    fun removingAScanRemovesItsFiles() {
        val dir = tmp.newFolder("o")
        val outbox = Outbox(dir)
        outbox.add(scan("scan-0002", photo = ByteArray(10), crop = ByteArray(10)))
        outbox.remove("scan-0002")
        assertEquals(0, outbox.count())
        assertEquals(emptyList<String>(), dir.list()!!.toList())
    }

    @Test
    fun theQueueFillsAtThirtyScans() {
        val outbox = Outbox(tmp.newFolder("o"))
        repeat(Outbox.MAX_QUEUED - 1) { outbox.add(scan("scan-%04d".format(it))) }
        assertFalse(outbox.isFull())
        outbox.add(scan("scan-9999"))
        assertTrue(outbox.isFull())
        outbox.remove("scan-9999")
        assertFalse(outbox.isFull())
    }

    @Test
    fun anUnfinishedWriteIsNotASavedScan() {
        val dir = tmp.newFolder("o")
        val outbox = Outbox(dir)
        File(dir, "scan-0003.photo").writeBytes(ByteArray(10))        // the crash came before the .json
        assertEquals(0, outbox.count())
        assertTrue(outbox.pending().isEmpty())
    }

    @Test
    fun scansComeBackOldestFirst() {
        val outbox = Outbox(tmp.newFolder("o"))
        outbox.add(scan("scan-b"))
        Thread.sleep(5)
        outbox.add(scan("scan-a"))
        assertEquals(listOf("scan-b", "scan-a"), outbox.pending().map { it.scanId })
    }
}
