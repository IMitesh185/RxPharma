package com.rxpharma.scanner.shop

import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.json.JSONObject

class ShopApiTest {
    @get:Rule val temp = TemporaryFolder()

    private val shopCert = HeldCertificate.Builder().commonName("RxPharma shop server").build()
    private val otherCert = HeldCertificate.Builder().commonName("someone else").build()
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

    private fun server(hosts: List<String> = listOf("127.0.0.1"), certPin: String = pin) = ShopServer(
        name = "SHOP-PC", hosts = hosts, port = shop.port, certSha256 = certPin, deviceId = "dev-1",
        deviceKey = "dev-1.secret", deviceName = "Ramesh's phone", owner = "Ramesh",
    )

    private fun json(code: Int, body: String) = MockResponse.Builder().code(code).body(body).build()

    @Test
    fun aPairingQrIsReadOnlyWhenItIsOurs() {
        val good = """{"rx":1,"server":"SHOP-PC","hosts":["192.168.1.20"],"port":8766,"cert":"${"ab".repeat(32)}","code":"abcDEF123_-x","kind":"phone"}"""
        val qr = PairingQr.parse(good)
        assertNotNull(qr)
        assertEquals(listOf("192.168.1.20"), qr!!.hosts)
        assertNull(PairingQr.parse("https://example.com"))
        assertNull(PairingQr.parse(good.replace("\"rx\":1", "\"rx\":2")))
        assertNull(PairingQr.parse(good.replace("ab".repeat(32), "short")))
        assertNull(PairingQr.parse(good.replace("\"hosts\":[\"192.168.1.20\"]", "\"hosts\":[]")))
        assertNull(PairingQr.parse(good.replace("\"kind\":\"phone\"", "\"kind\":\"pc\"")))
    }

    @Test
    fun everyCallCarriesTheDeviceKeyAndOnlyTalksToThePinnedServer() {
        shop.enqueue(json(200, """{"data":[{"receiptId":"r1","invoiceNo":"INV-1","distributor":"Medico","lineCount":3,"checkedCount":1}]}"""))
        val api = ShopApi(server = { server() }, deviceApi = 1)
        val bills = Parse.openBills(api.query("receiving.getOpenReceipts"))
        assertEquals("INV-1", bills.single().invoiceNo)
        val request = shop.takeRequest()
        assertEquals("Device dev-1.secret", request.headers["Authorization"])
        assertEquals("1", request.headers["X-RxPharma-Device-Api"])
        assertTrue(request.body!!.utf8().contains("receiving.getOpenReceipts"))

        val impostor = ShopApi(server = { server(certPin = sha256Hex(otherCert.certificate.encoded)) }, deviceApi = 1)
        try {
            impostor.query("receiving.getOpenReceipts")
            fail("talked to a server with another certificate")
        } catch (e: ShopError) {
            assertEquals(ShopError.Kind.NOT_THE_SHOP, e.kind)
        }
    }

    @Test
    fun aDeadAddressIsSkippedAndTheOneThatAnsweredIsRemembered() {
        shop.enqueue(json(200, """{"ok":true,"api":1}"""))
        var remembered = ""
        val api = ShopApi(server = { server(hosts = listOf("127.0.0.3", "127.0.0.1")) }, deviceApi = 1, onGoodHost = { remembered = it })
        assertEquals(1, api.health().getInt("api"))
        assertEquals("127.0.0.1", remembered)
    }

    @Test
    fun refusalsAreExplainedByKind() {
        val api = ShopApi(server = { server() }, deviceApi = 1)
        val cases = listOf(
            json(422, """{"ok":false,"code":"STALE_VERSION","rule":"x","message":"changed on another device"}""") to ShopError.Kind.REJECTED,
            json(401, """{"ok":false,"message":"no"}""") to ShopError.Kind.UNPAIRED,
            json(426, """{"ok":false,"message":"Update the RxPharma app"}""") to ShopError.Kind.UPDATE_NEEDED,
            json(503, """{"verdict":"unmatched","reason":"busy"}""") to ShopError.Kind.BUSY,
        )
        for ((response, kind) in cases) {
            shop.enqueue(response)
            try {
                api.command("receiving.confirmLine", JSONObject().put("receiptId", "r1"))
                fail("expected $kind")
            } catch (e: ShopError) {
                assertEquals(kind, e.kind)
                if (kind == ShopError.Kind.REJECTED) assertEquals("STALE_VERSION", e.code)
            }
        }
    }

    @Test
    fun pairingTradesTheCodeForADeviceKey() {
        shop.enqueue(json(200, """{"deviceId":"dev-9","key":"dev-9.k3y","kind":"phone","scope":"scanner","name":"Ramesh's phone","owner":"Ramesh","server":"SHOP-PC"}"""))
        val qr = PairingQr("SHOP-PC", listOf("127.0.0.1"), shop.port, pin, "pair-code-123", "phone")
        val paired = ShopApi(server = { null }, deviceApi = 1).pair(qr, "Ramesh's phone", "Ramesh")
        assertEquals("dev-9.k3y", paired.deviceKey)
        assertEquals("127.0.0.1", paired.lastGoodHost)
        val sent = JSONObject(shop.takeRequest().body!!.utf8())
        assertEquals("pair-code-123", sent.getString("code"))
    }

    @Test
    fun theOutboxKeepsScansThroughARestartAndSendsEachOnce() {
        val dir = temp.newFolder("outbox")
        val first = Outbox(dir)
        first.add(QueuedScan("scan-0001", "r1", "DOLO 650", "ppocr-v3-mobile/1", "t1", crop = byteArrayOf(1, 2, 3)))
        first.add(QueuedScan("scan-0002", "r1", "AZITHRAL", "ppocr-v3-mobile/1", "t2"))
        first.add(QueuedScan("scan-0003", "r1", "PAN 40", "ppocr-v3-mobile/1", "t3"))

        val reopened = Outbox(dir)                                  // the app was closed and opened again
        assertEquals(listOf("scan-0001", "scan-0002", "scan-0003"), reopened.pending().map { it.scanId })
        assertTrue(reopened.pending().first().crop!!.contentEquals(byteArrayOf(1, 2, 3)))

        shop.enqueue(json(200, """{"scanId":"scan-0001","proposal":{"verdict":"match","lineId":"l1","batchNo":"DL650A12"}}"""))
        shop.enqueue(json(422, """{"ok":false,"code":"ILLEGAL_TRANSITION","message":"this bill was already added to stock"}"""))
        shop.enqueue(json(503, """{"ok":false,"message":"the shop PC is busy"}"""))
        val api = ShopApi(server = { server() }, deviceApi = 1)
        val results = mutableListOf<SendResult>()
        val stopped = OutboxSender(reopened, api).sendAll { results += it }   // the third finds the PC busy
        assertEquals(ShopError.Kind.BUSY, stopped!!.kind)
        assertEquals(listOf("scan-0003"), reopened.pending().map { it.scanId })
        assertEquals("match", (results[0] as SendResult.Proposed).proposal.verdict)
        assertTrue((results[1] as SendResult.Refused).message.contains("already added to stock"))

        val sent = JSONObject(shop.takeRequest().body!!.utf8())
        assertEquals("scan-0001", sent.getString("scanId"))
        assertEquals("AQID", sent.getString("crop"))
    }
}
