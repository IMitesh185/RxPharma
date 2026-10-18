package com.rxpharma.scanner.mat

import com.rxpharma.scanner.capture.CaptureMeta
import com.rxpharma.scanner.shop.ShopApi
import com.rxpharma.scanner.shop.ShopError
import com.rxpharma.scanner.shop.ShopServer
import com.rxpharma.scanner.shop.sha256Hex
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class MatUploadsTest {
    @get:Rule val temp = TemporaryFolder()

    private val shopCert = HeldCertificate.Builder().commonName("RxPharma shop server").build()
    private lateinit var shop: MockWebServer

    @Before
    fun start() {
        shop = MockWebServer()
        shop.useHttps(HandshakeCertificates.Builder().heldCertificate(shopCert).build().sslSocketFactory())
        shop.start()
    }

    @After
    fun stop() = shop.close()

    private fun api() = ShopApi(
        server = {
            ShopServer("SHOP-PC", listOf("127.0.0.1"), shop.port, sha256Hex(shopCert.certificate.encoded), "dev-1", "dev-1.secret", "P", "R", station = "front")
        },
        deviceApi = 1,
    )

    private fun json(code: Int, body: String) = MockResponse.Builder().code(code).body(body).build()
    private val accepted = """{"matId":"mat-1","layout":"a4-6","slots":6,"found":[0,1,2,3],"pxPerMm":14.0,"textPx":28.0,"warnings":[],"state":"reading"}"""
    private val jpeg = ByteArray(2048) { (it * 7).toByte() }
    private val meta = CaptureMeta(stripsPerPhoto = 6, attempt = 1).toJson().toString()

    @Test
    fun aPhotoSurvivesARestartInTheCacheFolder() {
        val dir = temp.newFolder("mats")
        val p = MatOutbox(dir).add("mat-1", "a4-6", listOf(2, 5), meta, jpeg)
        val reopened = MatOutbox(dir)
        val back = reopened.pending().single()
        assertEquals(p, back)
        assertEquals(listOf(2, 5), back.only)
        assertEquals("a4-6", back.layout)
        assertTrue(reopened.jpeg(back)!!.contentEquals(jpeg))
        assertEquals(1, reopened.count())
    }

    @Test
    fun aDroppedConnectionKeepsThePhotoAndTheNextTryDeliversIt() {
        val outbox = MatOutbox(temp.newFolder("mats"))
        outbox.add("mat-1", "a4-6", emptyList(), meta, jpeg)
        shop.enqueue(json(503, """{"ok":false,"message":"busy"}"""))
        shop.enqueue(json(202, accepted))
        val uploader = MatUploader(outbox, api())
        val results = mutableListOf<MatUploadResult>()

        val stopped = uploader.sendAll { results += it }
        assertEquals(ShopError.Kind.BUSY, stopped!!.kind)
        assertEquals(1, outbox.count())
        assertTrue(results.isEmpty())

        assertNull(uploader.sendAll { results += it })
        assertEquals(0, outbox.count())
        val ok = results.single() as MatUploadResult.Accepted
        assertEquals(listOf(0, 1, 2, 3), ok.answer.found)
        assertEquals("mat-1", ok.pending.matId)
        val first = shop.takeRequest()
        val second = shop.takeRequest()
        assertTrue(first.body!!.toByteArray().contentEquals(jpeg))
        assertTrue(second.body!!.toByteArray().contentEquals(jpeg))
        assertEquals("0", second.url.queryParameter("wait"))
        assertNotNull(second.headers["X-Capture-Meta"])
    }

    @Test
    fun anUnreachableShopKeepsEveryPhotoInOrder() {
        val outbox = MatOutbox(temp.newFolder("mats"))
        outbox.add("mat-1", "a4-6", emptyList(), meta, jpeg)
        outbox.add("mat-1", "a4-6", listOf(3), meta, jpeg)
        shop.close()
        val stopped = MatUploader(outbox, api()).sendAll { }
        assertEquals(ShopError.Kind.UNREACHABLE, stopped!!.kind)
        assertEquals(listOf(emptyList<Int>(), listOf(3)), outbox.pending().map { it.only })
    }

    @Test
    fun aRescanGoesUpWithTheSameMatIdAndOnly() {
        val outbox = MatOutbox(temp.newFolder("mats"))
        outbox.add("mat-1", "a4-6", listOf(3), meta, jpeg)
        shop.enqueue(json(202, accepted))
        MatUploader(outbox, api()).sendAll { }
        val request = shop.takeRequest()
        assertEquals("mat-1", request.url.queryParameter("matId"))
        assertEquals("3", request.url.queryParameter("only"))
    }

    @Test
    fun missingMarkersIsAFinalRefusalSoThePhotoIsDroppedAndTheOnesFoundAreReported() {
        val outbox = MatOutbox(temp.newFolder("mats"))
        outbox.add("mat-1", "a4-6", emptyList(), meta, jpeg)
        shop.enqueue(json(422, """{"ok":false,"code":"MAT_MARKERS","message":"Only 1 of 4 markers visible.","found":[2]}"""))
        val results = mutableListOf<MatUploadResult>()
        assertNull(MatUploader(outbox, api()).sendAll { results += it })
        assertEquals(0, outbox.count())
        val refused = results.single() as MatUploadResult.Refused
        assertTrue(refused.markers)
        assertEquals(listOf(2), refused.found)
    }

    @Test
    fun anIdleStationKeepsThePhotoUntilTheStationIsReceiving() {
        val outbox = MatOutbox(temp.newFolder("mats"))
        outbox.add("mat-1", "a4-6", emptyList(), meta, jpeg)
        shop.enqueue(json(409, """{"ok":false,"code":"STATION_IDLE","message":"not receiving"}"""))
        shop.enqueue(json(202, accepted))
        val uploader = MatUploader(outbox, api())
        assertTrue(uploader.sendAll { }!!.isStationIdle)
        assertEquals(1, outbox.count())
        assertNull(uploader.sendAll { })
        assertEquals(0, outbox.count())
    }

    @Test
    fun aTooLargePhotoIsRefusedForGood() {
        val outbox = MatOutbox(temp.newFolder("mats"))
        outbox.add("mat-1", "a4-6", emptyList(), meta, jpeg)
        shop.enqueue(json(413, """{"ok":false,"message":"too large"}"""))
        val results = mutableListOf<MatUploadResult>()
        assertNull(MatUploader(outbox, api()).sendAll { results += it })
        assertEquals(0, outbox.count())
        assertEquals(false, (results.single() as MatUploadResult.Refused).markers)
    }
}
