package com.rxpharma.scanner.shop

import com.rxpharma.scanner.ui.PrescriptionText
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class PrescriptionTest {
    @get:Rule val temp = TemporaryFolder()

    private val shopCert = HeldCertificate.Builder().commonName("RxPharma shop server").build()
    private lateinit var shop: MockWebServer
    private val pin get() = sha256Hex(shopCert.certificate.encoded)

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
            ShopServer(
                name = "SHOP-PC", hosts = listOf("127.0.0.1"), port = shop.port, certSha256 = pin, deviceId = "dev-1",
                deviceKey = "dev-1.secret", deviceName = "Ramesh's phone", owner = "Ramesh",
            )
        },
        deviceApi = 1,
    )

    private fun json(code: Int, body: String) = MockResponse.Builder().code(code).body(body).build()

    private val jpeg = byteArrayOf(1, 2, 3)

    private fun rx(id: String = "11111111-2222-3333-4444-555555555555", saleId: String = "sale-9", billNo: String = "", note: String = "") =
        QueuedPrescription(id, saleId, billNo, "2026-10-18T10:00:00Z", note, jpeg)

    // ---- the request ---------------------------------------------------------

    @Test
    fun thePhotoIsPostedWithTheDeviceKeyAndTheDocumentedBody() {
        shop.enqueue(json(200, """{"prescriptionId":"11111111-2222-3333-4444-555555555555","billNo":"B-1042","replayed":false}"""))
        val answer = api().postPrescription(rx(note = "Dr Rao"))
        assertEquals("B-1042", answer.billNo)
        assertFalse(answer.replayed)

        val request = shop.takeRequest()
        assertEquals("POST", request.method)
        assertEquals("/prescriptions", request.url.encodedPath)
        assertEquals("Device dev-1.secret", request.headers["Authorization"])
        assertEquals("1", request.headers["X-RxPharma-Device-Api"])
        val body = JSONObject(request.body!!.utf8())
        assertEquals("11111111-2222-3333-4444-555555555555", body.getString("prescriptionId"))
        assertEquals("sale-9", body.getString("saleId"))
        assertEquals("2026-10-18T10:00:00Z", body.getString("takenAt"))
        assertEquals("Dr Rao", body.getString("note"))
        assertEquals("AQID", body.getString("photo"))
        assertFalse("no bill number was typed", body.has("billNo"))
    }

    @Test
    fun aTypedBillNumberIsSentAndEmptyOptionsAreLeftOut() {
        val body = rx(saleId = "", billNo = "B-77").body()
        assertEquals("B-77", body.getString("billNo"))
        assertFalse(body.has("saleId"))
        assertFalse(body.has("note"))
        assertTrue(PrescriptionRules.isValidId(PrescriptionRules.newId()))
        assertFalse(PrescriptionRules.isValidId("short"))
        assertFalse(PrescriptionRules.isValidId("has space in it"))
    }

    @Test
    fun theNoteIsCutToTwoHundredCharacters() {
        assertEquals(200, PrescriptionRules.cleanNote(" " + "x".repeat(300)).length)
        assertEquals("", PrescriptionRules.cleanNote("   "))
    }

    // ---- sale or bill number -------------------------------------------------

    @Test
    fun aSaleOrABillNumberIsNeeded() {
        assertNotNull(PrescriptionRules.problem("", ""))
        assertNotNull(PrescriptionRules.problem("  ", " "))
        assertNull(PrescriptionRules.problem("sale-9", ""))
        assertNull(PrescriptionRules.problem("", "B-77"))
        assertNull(PrescriptionRules.problem("sale-9", "B-77"))
        assertTrue(PrescriptionRules.NEED_BILL.contains("bill number"))
        assertEquals(PrescriptionRules.NEED_BILL, PrescriptionText.billHint(""))
        assertEquals(PrescriptionText.ON_BILL, PrescriptionText.billHint("sale-9"))
    }

    // ---- retries -------------------------------------------------------------

    @Test
    fun aRetryAfterADroppedConnectionSendsTheSameIdAndIsNotCountedTwice() {
        val outbox = Outbox(temp.newFolder("outbox"))
        outbox.add(rx())

        shop.enqueue(json(503, """{"ok":false,"message":"the shop PC is busy"}"""))
        val first = OutboxSender(outbox, api()).sendAll { }
        assertEquals(ShopError.Kind.BUSY, first!!.kind)
        assertEquals("the photo is kept", 1, outbox.count())

        shop.enqueue(json(200, """{"prescriptionId":"11111111-2222-3333-4444-555555555555","billNo":"B-1042","replayed":true}"""))
        val results = mutableListOf<SendResult>()
        assertNull(OutboxSender(outbox, api()).sendAll { results += it })
        assertEquals(0, outbox.count())
        val attached = results.single() as SendResult.Attached
        assertTrue(attached.answer.replayed)
        assertEquals("Attached to bill B-1042.", PrescriptionText.late(attached))

        val ids = listOf(shop.takeRequest(), shop.takeRequest()).map { JSONObject(it.body!!.utf8()).getString("prescriptionId") }
        assertEquals(listOf("11111111-2222-3333-4444-555555555555", "11111111-2222-3333-4444-555555555555"), ids)
    }

    @Test
    fun aPhotoWaitsWhenThePcCannotBeReached() {
        val outbox = Outbox(temp.newFolder("outbox"))
        outbox.add(rx())
        val unreachable = ShopApi(server = { ShopServer("SHOP-PC", listOf("127.0.0.3"), 1, pin, "d", "k", "p", "o") }, deviceApi = 1)
        val error = OutboxSender(outbox, unreachable).sendAll { }
        assertEquals(ShopError.Kind.UNREACHABLE, error!!.kind)
        assertEquals(1, outbox.count())
    }

    @Test
    fun aPhotoTheServerRefusesIsReportedAndDropped() {
        val outbox = Outbox(temp.newFolder("outbox"))
        outbox.add(rx(id = "rx-no-bill-1", saleId = "gone"))
        outbox.add(rx(id = "rx-bad-photo", saleId = "sale-9"))
        shop.enqueue(json(422, """{"ok":false,"code":"NO_BILL","rule":"prescription.bill","message":"No bill is named."}"""))
        shop.enqueue(json(400, """{"ok":false,"code":"BAD_PHOTO","rule":"prescription.photo","message":"That photo could not be read."}"""))
        val results = mutableListOf<SendResult>()
        assertNull(OutboxSender(outbox, api()).sendAll { results += it })
        assertEquals(0, outbox.count())
        assertEquals("Not attached. No bill is named.", PrescriptionText.late(results[0]))
        assertTrue((results[1] as SendResult.Refused).message.contains("could not be read"))
    }

    @Test
    fun aSavedPhotoIsDescribedInPlainWords() {
        assertEquals("Saved. It will be sent when the shop PC is reachable.", PrescriptionText.SAVED)
        assertEquals("Attached to the bill.", PrescriptionText.attached(""))
        assertEquals("1 prescription photo is waiting to be sent", PrescriptionText.waiting(1))
        assertEquals("3 prescription photos are waiting to be sent", PrescriptionText.waiting(3))
    }

    // ---- the photo -----------------------------------------------------------

    @Test
    fun aBigPhotoIsScaledToAboutTwentyFourHundredPixels() {
        assertEquals(2400 to 1800, PrescriptionPhoto.scaledSize(4000, 3000))
        assertEquals(1800 to 2400, PrescriptionPhoto.scaledSize(3000, 4000))
        assertEquals(1600 to 1200, PrescriptionPhoto.scaledSize(1600, 1200))
        assertEquals(1, PrescriptionPhoto.sampleSize(4000, 3000))
        assertEquals(2, PrescriptionPhoto.sampleSize(5000, 4000))
        assertEquals(4, PrescriptionPhoto.sampleSize(9600, 7200))
        assertTrue(PrescriptionPhoto.TARGET_BYTES < PrescriptionRules.PHOTO_MAX_BYTES)
    }
}
