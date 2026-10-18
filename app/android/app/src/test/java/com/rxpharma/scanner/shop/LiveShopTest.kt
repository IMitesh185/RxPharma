package com.rxpharma.scanner.shop

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.awt.image.BufferedImage
import java.io.ByteArrayOutputStream
import java.time.Instant
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import javax.imageio.ImageIO

/**
 * The phone's own requests against a REAL shop server: pairing over the pinned
 * certificate, a bill received end to end, and what the server must refuse.
 * Skipped unless RXPHARMA_LIVE_QR (the pairing QR text shown on the PC) and
 * RXPHARMA_LIVE_INVOICE (an open one-line bill, batch LX2041 exp 01/2028) are set;
 * see app/android/README.md.
 */
class LiveShopTest {
    @get:Rule val temp = TemporaryFolder()

    @Test
    fun aBillIsReceivedFromThisPhoneOnTheRealServer() {
        val qrText = System.getenv("RXPHARMA_LIVE_QR")
        assumeTrue("set RXPHARMA_LIVE_QR to run against a real shop server", !qrText.isNullOrBlank())
        val qr = PairingQr.parse(qrText!!) ?: error("not a pairing QR: $qrText")
        val invoiceNo = System.getenv("RXPHARMA_LIVE_INVOICE") ?: error("set RXPHARMA_LIVE_INVOICE")

        var paired: ShopServer? = null
        val api = ShopApi(server = { paired }, deviceApi = 1)
        val server = api.pair(qr, "Live test phone", "Tester").also { paired = it }
        assertEquals(server.deviceId, api.me().optString("deviceId"))
        assertTrue(api.health().optBoolean("ok"))

        val receiving = Receiving(api)
        val rid = receiving.openBills().firstOrNull { it.invoiceNo == invoiceNo }?.receiptId ?: error("$invoiceNo is not open")
        val line = receiving.bill(rid)!!.lines.single()

        val noticed = CountDownLatch(1)
        val live = api.events(listOf("receipt:$rid"), null, ShopApi.listener(onChange = { _, _ -> noticed.countDown() }, onFailure = {}))

        // a strip read on the phone and one typed by hand, through the outbox as the app sends them
        val outbox = Outbox(temp.newFolder("outbox"))
        val read = QueuedScan(UUID.randomUUID().toString(), rid, "LIVEX 500\nParacetamol Tablets IP 500 mg\nB.No. LX2041\nEXP. 01/2028",
            "ppocr-v3-mobile/1", Instant.now().toString(), crop = jpeg())
        val typed = QueuedScan(UUID.randomUUID().toString(), rid, "", "manual", Instant.now().toString(),
            lineHint = line.lineId, manual = true, batchNo = "LX2042", exp = "03/2028")
        outbox.add(read)
        outbox.add(typed)
        val results = mutableListOf<SendResult>()
        assertNull(OutboxSender(outbox, api).sendAll { results += it })
        assertEquals(0, outbox.count())
        val proposals = results.map { (it as SendResult.Proposed).proposal }
        assertEquals("match", proposals[0].verdict)
        assertEquals(line.lineId, proposals[0].lineId)
        assertEquals("manual", proposals[1].verdict)

        outbox.add(read)                                   // its answer was lost: sent again, still one scan
        assertNull(OutboxSender(outbox, api).sendAll { })
        assertEquals(2, receiving.bill(rid)!!.scans.size)

        for ((scan, p) in listOf(read, typed).zip(proposals)) {
            receiving.confirmScan(rid, scan.scanId, line.lineId, p.batchNo, p.exp, p.mrp)
        }
        receiving.setCount(rid, line.lineId, "LX2041", 6)
        receiving.setCount(rid, line.lineId, "lx-2042", 4)   // the same batch however it is typed
        var bill = receiving.bill(rid)!!
        assertEquals(listOf("LX2041", "LX2042"), bill.batchesFor(line.lineId).map { it.batchNo })
        assertEquals(4, bill.myCount(line.lineId, "LX2042", server.deviceId))
        assertEquals(10, bill.totalCounted(line.lineId))
        assertTrue(bill.undecided.isEmpty())

        // two phones confirm the line from what they both saw: the second is told, not applied
        val seen = bill.line(line.lineId)!!.version
        assertEquals(10, receiving.confirmLine(rid, line.lineId, seen).optInt("receivedQty"))
        val stale = runCatching { receiving.confirmLine(rid, line.lineId, seen) }.exceptionOrNull() as ShopError
        assertEquals("STALE_VERSION", stale.code)

        receiving.here(rid, line.lineId, 0)
        val summary = receiving.summary(rid)!!
        assertTrue(summary.ready)
        assertEquals(1, summary.checked)

        // a phone receives; it may not sell or change settings
        val sale = runCatching { api.command("sale.start", JSONObject()) }.exceptionOrNull() as ShopError
        assertEquals(ShopError.Kind.NOT_ALLOWED, sale.kind)
        val settings = runCatching { api.get("/devices") }.exceptionOrNull() as ShopError
        assertEquals(ShopError.Kind.NOT_ALLOWED, settings.kind)

        assertTrue("a live notice arrived for the bill", noticed.await(10, TimeUnit.SECONDS))
        live.cancel()
        receiving.leaving(rid)

        receiving.acceptGoods(rid, receiving.bill(rid)!!.version)
        assertFalse(receiving.openBills().any { it.receiptId == rid })
    }

    private fun jpeg(): ByteArray = ByteArrayOutputStream().use { out ->
        ImageIO.write(BufferedImage(60, 20, BufferedImage.TYPE_INT_RGB), "jpg", out)
        out.toByteArray()
    }
}
