package com.rxpharma.scanner.shop

import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test

class StationApiTest {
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

    private fun server(station: String = "front") = ShopServer(
        name = "SHOP-PC", hosts = listOf("127.0.0.1"), port = shop.port, certSha256 = pin, deviceId = "dev-1",
        deviceKey = "dev-1.secret", deviceName = "Counter phone", owner = "Ramesh", station = station,
    )

    private fun api() = ShopApi(server = { server() }, deviceApi = 1)

    private fun json(code: Int, body: String) = MockResponse.Builder().code(code).body(body).build()

    // ---- pairing -------------------------------------------------------------

    @Test
    fun thePairingQrCarriesTheStationAndDefaultsToMain() {
        val base = """{"rx":1,"server":"SHOP-PC","hosts":["192.168.1.20"],"port":8766,"cert":"${"ab".repeat(32)}","code":"abcDEF123_-x","kind":"phone""""
        assertEquals("front", PairingQr.parse("$base,\"station\":\"front\"}")!!.station)
        assertEquals("main", PairingQr.parse("$base}")!!.station)
        assertEquals("main", PairingQr.parse("$base,\"station\":\"\"}")!!.station)
        assertNull(PairingQr.parse("$base,\"station\":\"has space\"}"))
        assertNull(PairingQr.parse("$base,\"station\":\"${"x".repeat(41)}\"}"))
        assertEquals("Counter_2-b", PairingQr.parse("$base,\"station\":\"Counter_2-b\"}")!!.station)
    }

    @Test
    fun pairingStoresTheStationTheServerSays() {
        shop.enqueue(json(200, """{"deviceId":"dev-9","key":"dev-9.k3y","kind":"phone","scope":"scanner","name":"P","owner":"R","server":"SHOP-PC","station":"back"}"""))
        val qr = PairingQr("SHOP-PC", listOf("127.0.0.1"), shop.port, pin, "pair-code-123", "phone", station = "front")
        assertEquals("back", ShopApi(server = { null }, deviceApi = 1).pair(qr, "P", "R").station)

        shop.enqueue(json(200, """{"deviceId":"dev-9","key":"dev-9.k3y","kind":"phone","scope":"scanner","name":"P","owner":"R","server":"SHOP-PC"}"""))
        assertEquals("front", ShopApi(server = { null }, deviceApi = 1).pair(qr, "P", "R").station)
    }

    @Test
    fun theStationIsPersistedWithThePairing() {
        val s = server("front")
        val back = ShopServer.fromJson(JSONObject(s.toJson().toString()), "key")
        assertEquals("front", back.station)
        val old = JSONObject(s.toJson().toString()).apply { remove("station") }     // stored by an older app
        assertEquals("main", ShopServer.fromJson(old, "key").station)
    }

    // ---- GET /station/current ------------------------------------------------

    @Test
    fun theStationStateIsReadAndNamedForTheBanner() {
        shop.enqueue(json(200, """{"station":"front","name":"Counter 1","mode":"counter","saleId":"s1","receiptId":"","active":true,"updatedAt":"2026-10-10T10:00:00Z","phones":2}"""))
        val st = api().currentStation()
        val request = shop.takeRequest()
        assertEquals("/station/current", request.url.encodedPath)
        assertEquals("Device dev-1.secret", request.headers["Authorization"])
        assertEquals(StationMode.COUNTER, st.mode)
        assertEquals("Counter · Counter 1", st.label())
        assertEquals("s1", st.currentSaleId)
        assertEquals(2, st.phones)

        shop.enqueue(json(200, """{"station":"front","name":"","mode":"receiving","saleId":"","receiptId":"r1","active":true,"updatedAt":"","phones":1}"""))
        val receiving = api().currentStation()
        assertEquals("Receiving bill", receiving.label())
        assertEquals("", receiving.currentSaleId)
        shop.enqueue(json(200, """{"station":"front","name":"x","mode":"counter","saleId":"s2","receiptId":"","active":false,"updatedAt":"","phones":0}"""))
        val stale = api().currentStation()
        assertEquals(StationMode.IDLE, stale.effectiveMode)
        assertEquals("Idle", stale.label())
        assertEquals("a station not heard from is on no bill", "", stale.currentSaleId)
        shop.enqueue(json(200, """{"station":"front","mode":"weird","active":true}"""))
        assertEquals(StationMode.IDLE, api().currentStation().effectiveMode)
    }
}
