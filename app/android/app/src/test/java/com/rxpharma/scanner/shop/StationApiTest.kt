package com.rxpharma.scanner.shop

import com.rxpharma.scanner.capture.CaptureMeta
import com.rxpharma.scanner.capture.Lighting
import com.rxpharma.scanner.capture.Strategy
import com.rxpharma.scanner.capture.TorchPolicy
import com.rxpharma.scanner.ui.CounterUi
import com.rxpharma.scanner.ui.ScannerViewModel
import com.rxpharma.scanner.ui.StationText
import com.rxpharma.scanner.ui.UiState
import com.rxpharma.scanner.ui.MatUi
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
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.net.URLDecoder

class StationApiTest {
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

    private fun server(station: String = "front") = ShopServer(
        name = "SHOP-PC", hosts = listOf("127.0.0.1"), port = shop.port, certSha256 = pin, deviceId = "dev-1",
        deviceKey = "dev-1.secret", deviceName = "Counter phone", owner = "Ramesh", station = station,
    )

    private fun api() = ShopApi(server = { server() }, deviceApi = 1)

    private fun json(code: Int, body: String) = MockResponse.Builder().code(code).body(body).build()

    private val counterAnswer = """{"scanId":"scan-0001","mode":"counter","duplicate":false,"result":{
        "verdict":"confident","reason":"exact batch and expiry match","medId":"m1","medName":"Dolo 650","medVerified":true,
        "batchId":"b1","batchNo":"DL650A12","batchOptions":[],"expiryAgrees":"yes","score":1.0,"runnerUp":0.4,"candidates":2,
        "read":{"batch":"DL650A12","exp":"03/27","mfg":"","mrp":"34.20","pack":""},"rawText":"DOLO 650 B.No DL650A12","timings":{"total":412},"source":"phone"}}"""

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
        assertEquals(2, st.phones)

        shop.enqueue(json(200, """{"station":"front","name":"","mode":"receiving","saleId":"","receiptId":"r1","active":true,"updatedAt":"","phones":1}"""))
        assertEquals("Receiving bill", api().currentStation().label())
        shop.enqueue(json(200, """{"station":"front","name":"x","mode":"counter","saleId":"","receiptId":"","active":false,"updatedAt":"","phones":0}"""))
        val stale = api().currentStation()
        assertEquals(StationMode.IDLE, stale.effectiveMode)
        assertEquals("Idle", stale.label())
        shop.enqueue(json(200, """{"station":"front","mode":"weird","active":true}"""))
        assertEquals(StationMode.IDLE, api().currentStation().effectiveMode)
    }

    @Test
    fun theLiveStateReducerClosesScreensThatNoLongerApply() {
        fun st(mode: String) = StationState("front", "", StationMode.of(mode), "", "", true, "", 1)
        val receiving = UiState(station = st("receiving"), mat = MatUi(matId = "m"))
        assertEquals(StationMode.RECEIVING, ScannerViewModel.onStation(receiving, st("receiving")).stationMode)
        assertNotNull(ScannerViewModel.onStation(receiving, st("receiving")).mat)
        assertNull(ScannerViewModel.onStation(receiving, st("counter")).mat)
        val counter = UiState(station = st("counter"), counter = CounterUi(status = "done"))
        assertEquals("", ScannerViewModel.onStation(counter, st("idle")).counter.status)
        assertEquals("done", ScannerViewModel.onStation(counter, st("counter")).counter.status)
        assertFalse(UiState(station = st("counter"), stationOnline = false).stationMode == StationMode.COUNTER)
    }

    // ---- POST /station/scan --------------------------------------------------

    @Test
    fun aCounterScanSendsTheTextAndTheCaptureMeta() {
        shop.enqueue(json(200, counterAnswer))
        val meta = CaptureMeta(strategy = Strategy.B, torch = TorchPolicy.ON, lighting = Lighting.LED, trial = true, burst = 3, burstPick = 2)
        val answer = api().postScan("scan-0001", text = "DOLO 650 B.No DL650A12", takenAt = "2026-10-10T10:00:00Z", meta = meta.toJson())
        val request = shop.takeRequest()
        assertEquals("/station/scan", request.url.encodedPath)
        val sent = JSONObject(request.body!!.utf8())
        assertEquals("scan-0001", sent.getString("scanId"))
        assertEquals("DOLO 650 B.No DL650A12", sent.getString("text"))
        assertFalse(sent.has("photo"))
        assertEquals("B", sent.getJSONObject("meta").getString("strategy"))
        assertTrue(sent.getJSONObject("meta").getBoolean("trial"))
        assertEquals("counter", answer.mode)
        val r = answer.counter!!
        assertEquals("Dolo 650", r.medName)
        assertEquals("DL650A12", r.batchNo)
        assertEquals("DL650A12", r.readBatch)
        assertEquals("phone", r.source)
        assertEquals(CounterResult.Outcome.CONFIDENT, r.outcome)
        assertTrue(r.summary(), r.summary().contains("Dolo 650") && r.summary().contains("DL650A12"))
    }

    @Test
    fun aPhotoIsSentOnlyWhenGiven() {
        shop.enqueue(json(200, counterAnswer))
        api().postScan("scan-0002", photo = byteArrayOf(1, 2, 3))
        val sent = JSONObject(shop.takeRequest().body!!.utf8())
        assertEquals("AQID", sent.getString("photo"))
        assertFalse(sent.has("text"))
    }

    @Test
    fun theThreeCounterVerdictsMapToThreeOutcomes() {
        fun outcome(verdict: String) = Parse.counterResult(JSONObject("""{"verdict":"$verdict"}""")).outcome
        assertEquals(CounterResult.Outcome.CONFIDENT, outcome("confident"))
        assertEquals(CounterResult.Outcome.CHECK, outcome("check"))
        assertEquals(CounterResult.Outcome.CHECK, outcome("ambiguous"))
        assertEquals(CounterResult.Outcome.UNMATCHED, outcome("unmatched"))
        assertEquals(CounterResult.Outcome.UNMATCHED, outcome(""))
    }

    @Test
    fun aRepeatedScanIsMarkedDuplicate() {
        shop.enqueue(json(200, counterAnswer.replace("\"duplicate\":false", "\"duplicate\":true")))
        assertTrue(api().postScan("scan-0001", text = "x").duplicate)
    }

    @Test
    fun anIdleStationRefusesWith409() {
        shop.enqueue(json(409, """{"ok":false,"code":"STATION_IDLE","message":"Nothing is open on the shop PC."}"""))
        try {
            api().postScan("scan-0003", text = "x")
            fail("expected STATION_IDLE")
        } catch (e: ShopError) {
            assertTrue(e.isStationIdle)
            assertEquals("STATION_IDLE", e.code)
            assertEquals(409, e.status)
            assertEquals("Nothing is open on the shop PC.", e.message)
        }
    }

    @Test
    fun aReceivingAnswerCarriesTheProposal() {
        shop.enqueue(json(200, """{"scanId":"scan-0004","mode":"receiving","receiptId":"r1","proposal":{"verdict":"match","lineId":"l1","batchNo":"B1"},"status":"proposed","replayed":false}"""))
        val a = api().postScan("scan-0004", text = "x")
        assertEquals("receiving", a.mode)
        assertEquals("r1", a.receiptId)
        assertEquals("match", a.proposal!!.verdict)
        assertNull(a.counter)
    }

    // ---- the outbox: never lost, never sent twice -------------------------------

    @Test
    fun aCounterScanWaitsInTheOutboxAndKeepsItsIdWhenSentAgain() {
        val outbox = Outbox(temp.newFolder("outbox"))
        val meta = CaptureMeta(burst = 3).toJson().toString()
        outbox.add(QueuedScan("scan-0010", "", "DOLO 650", "v", "2026-10-10T10:00:00Z", target = QueuedScan.TARGET_STATION, meta = meta))
        outbox.add(QueuedScan("scan-0011", "r1", "AZITHRAL", "v", "t"))      // a bill scan is still its own kind

        val reopened = Outbox(temp.root.resolve("outbox"))
        assertEquals(listOf("scan-0010", "scan-0011"), reopened.pending().map { it.scanId })
        assertTrue(reopened.pending().first().isStation)
        assertFalse(reopened.pending().last().isStation)

        shop.enqueue(json(503, """{"ok":false,"message":"busy"}"""))
        shop.enqueue(json(200, counterAnswer))
        shop.enqueue(json(200, """{"scanId":"scan-0011","proposal":{"verdict":"match","lineId":"l1","batchNo":"B1"}}"""))
        val results = mutableListOf<SendResult>()
        val sender = OutboxSender(reopened, api())
        assertEquals(ShopError.Kind.BUSY, sender.sendAll { results += it }!!.kind)
        assertEquals(2, reopened.count())                                       // kept
        assertNull(sender.sendAll { results += it })
        assertEquals(0, reopened.count())

        val first = JSONObject(shop.takeRequest().body!!.utf8())
        val second = shop.takeRequest()
        assertEquals("/station/scan", second.url.encodedPath)
        assertEquals(first.getString("scanId"), JSONObject(second.body!!.utf8()).getString("scanId"))
        assertEquals("DOLO 650", first.getString("text"))
        assertEquals(3, first.getJSONObject("meta").getInt("burst"))
        assertEquals("/receiving/scans", shop.takeRequest().url.encodedPath)
        assertEquals(2, results.size)
        assertTrue(results[0] is SendResult.Station)
        assertTrue(results[1] is SendResult.Proposed)
    }

    @Test
    fun aPhotoFallbackScanKeepsItsPhotoOnDisk() {
        val outbox = Outbox(temp.newFolder("outbox"))
        outbox.add(QueuedScan("scan-0020", "", "", "v", "t", photo = byteArrayOf(9, 8, 7), target = QueuedScan.TARGET_STATION, meta = "{}"))
        shop.enqueue(json(200, counterAnswer))
        assertNull(OutboxSender(Outbox(temp.root.resolve("outbox")), api()).sendAll { })
        val sent = JSONObject(shop.takeRequest().body!!.utf8())
        assertEquals("CQgH", sent.getString("photo"))
        assertFalse(sent.has("text"))
    }

    @Test
    fun anIdleStationKeepsTheScanForAWhileThenGivesItBack() {
        val outbox = Outbox(temp.newFolder("outbox"))
        outbox.add(QueuedScan("scan-0030", "", "x", "v", "t", target = QueuedScan.TARGET_STATION))
        val queuedAt = outbox.pending().single().queuedAt
        val idle = """{"ok":false,"code":"STATION_IDLE","message":"idle"}"""
        shop.enqueue(json(409, idle))
        shop.enqueue(json(409, idle))
        val results = mutableListOf<SendResult>()

        val soon = OutboxSender(outbox, api()) { queuedAt + 5_000 }
        assertTrue(soon.sendAll { results += it }!!.isStationIdle)
        assertEquals(1, outbox.count())
        assertTrue(results.isEmpty())

        val late = OutboxSender(outbox, api()) { queuedAt + OutboxSender.STATION_IDLE_TTL_MS + 1 }
        assertNull(late.sendAll { results += it })
        assertEquals(0, outbox.count())
        val refused = results.single() as SendResult.Refused
        assertTrue(refused.message, refused.message.contains("idle"))
    }

    @Test
    fun aScanTheServerRefusesIsReportedAndDropped() {
        val outbox = Outbox(temp.newFolder("outbox"))
        outbox.add(QueuedScan("scan-0040", "", "x", "v", "t", target = QueuedScan.TARGET_STATION))
        shop.enqueue(json(403, """{"ok":false,"message":"not a scanner"}"""))
        val results = mutableListOf<SendResult>()
        assertNull(OutboxSender(outbox, api()).sendAll { results += it })
        assertEquals(0, outbox.count())
        assertTrue(results.single() is SendResult.Refused)
    }

    // ---- POST /station/scan-mat ----------------------------------------------

    private val accepted = """{"matId":"mat-1","layout":"a4-6","slots":6,"found":[0,1,2,3],"pxPerMm":14.2,"textPx":28.4,"warnings":["slot 3 is dark"],"state":"reading"}"""

    @Test
    fun aMatPhotoGoesUpAsRawJpegWithItsQueryAndMetaHeader() {
        shop.enqueue(json(202, accepted))
        val jpeg = ByteArray(5000) { (it % 251).toByte() }
        val meta = CaptureMeta(deviceModel = "Pixel 7", stripsPerPhoto = 6, slot = 4, attempt = 2, trial = true).toJson()
        val a = api().postMat("mat-1", "a4-6", jpeg, only = listOf(1, 4), wait = false, meta = meta)
        val request = shop.takeRequest()
        assertEquals("POST", request.method)
        assertEquals("/station/scan-mat", request.url.encodedPath)
        assertEquals("mat-1", request.url.queryParameter("matId"))
        assertEquals("a4-6", request.url.queryParameter("layout"))
        assertEquals("1,4", request.url.queryParameter("only"))
        assertEquals("0", request.url.queryParameter("wait"))
        assertEquals("image/jpeg", request.headers["Content-Type"]!!.substringBefore(';'))
        assertTrue(request.body!!.toByteArray().contentEquals(jpeg))
        val header = request.headers["X-Capture-Meta"]!!
        assertFalse(header.contains(' ') || header.contains('{'))
        assertEquals("Pixel 7", JSONObject(URLDecoder.decode(header, "UTF-8")).getString("deviceModel"))
        assertEquals(4, JSONObject(URLDecoder.decode(header, "UTF-8")).getInt("slot"))

        assertEquals("mat-1", a.matId)
        assertEquals(6, a.slots)
        assertEquals(listOf(0, 1, 2, 3), a.found)
        assertEquals(28.4, a.textPx, 1e-9)
        assertEquals(listOf("slot 3 is dark"), a.warnings)
        assertEquals("reading", a.state)
    }

    @Test
    fun theOnlyParameterAndMetaAreLeftOutWhenNotNeeded() {
        shop.enqueue(json(202, accepted))
        api().postMat("mat-2", "a3-20", byteArrayOf(1))
        val request = shop.takeRequest()
        assertNull(request.url.queryParameter("only"))
        assertNull(request.headers["X-Capture-Meta"])
        assertEquals("a3-20", request.url.queryParameter("layout"))
    }

    @Test
    fun missingMarkersCome422WithTheOnesFound() {
        shop.enqueue(json(422, """{"ok":false,"code":"MAT_MARKERS","message":"Only 2 of the 4 corner markers are visible.","found":[0,2]}"""))
        try {
            api().postMat("mat-3", "a4-6", byteArrayOf(1))
            fail("expected MAT_MARKERS")
        } catch (e: ShopError) {
            assertTrue(e.isMatMarkers)
            assertEquals(ShopError.Kind.REJECTED, e.kind)
            assertEquals(listOf(0, 2), e.foundMarkers)
            assertTrue(StationText.refused(e.message!!, true, e.foundMarkers).contains("found 0, 2"))
        }
    }

    @Test
    fun matPhotoOnAnIdleStationIs409() {
        shop.enqueue(json(409, """{"ok":false,"code":"STATION_IDLE","message":"not receiving"}"""))
        try {
            api().postMat("mat-4", "a4-6", byteArrayOf(1))
            fail()
        } catch (e: ShopError) {
            assertTrue(e.isStationIdle)
        }
    }

    // ---- GET /station/mat/{id} -----------------------------------------------

    @Test
    fun theMatStatusGivesEverySlotItsChip() {
        shop.enqueue(json(200, """{"matId":"mat-1","layout":"a4-6","receiptId":"r1","state":"reading","pxPerMm":14.2,"textPx":28.4,"warnings":[],
            "slots":[
              {"slot":1,"attempt":1,"state":"read","scanId":"a","text":"DOLO","verdict":"match","lineId":"l1","medName":"Dolo 650","batchNo":"B1","exp":"03/27","reason":"","flags":[],"duplicateOf":null,"status":"proposed"},
              {"slot":2,"attempt":1,"state":"read","scanId":"b","text":"X","verdict":"check","lineId":"l2","medName":"Pan 40","batchNo":"B2","exp":"","reason":"expiry differs","flags":["expiry_differs"],"duplicateOf":null,"status":"proposed"},
              {"slot":3,"attempt":1,"state":"read","scanId":"c","text":"Y","verdict":"not_on_bill","lineId":"","medName":"","batchNo":"","exp":"","reason":"","flags":[],"duplicateOf":1,"status":"proposed"},
              {"slot":4,"attempt":1,"state":"unreadable","scanId":"","text":"","verdict":"","lineId":"","medName":"","batchNo":"","exp":"","reason":"","flags":[],"duplicateOf":null,"status":""},
              {"slot":5,"attempt":1,"state":"empty","scanId":"","text":"","verdict":"","lineId":"","medName":"","batchNo":"","exp":"","reason":"","flags":[],"duplicateOf":null,"status":""},
              {"slot":6,"attempt":1,"state":"pending","scanId":"","text":"","verdict":"","lineId":"","medName":"","batchNo":"","exp":"","reason":"","flags":[],"duplicateOf":null,"status":""}],
            "summary":{"total":6,"read":3,"matched":1,"check":1,"unmatched":1,"empty":1,"unreadable":1}}"""))
        val m = api().mat("mat-1")
        assertEquals("/station/mat/mat-1", shop.takeRequest().url.encodedPath)
        assertFalse(m.done)
        assertEquals(6, m.slots.size)
        assertEquals(
            listOf(SlotChip.MATCHED, SlotChip.CHECK, SlotChip.NOT_ON_BILL, SlotChip.UNREAD, SlotChip.EMPTY, SlotChip.PENDING),
            m.slots.map { it.chip() },
        )
        assertEquals("Dolo 650", m.slot(1)!!.medName)
        assertEquals(1, m.slot(3)!!.duplicateOf)
        assertNull(m.slot(2)!!.duplicateOf)
        assertEquals(1, m.summary.matched)
        assertEquals(6, m.summary.total)
        assertEquals("1 pending, 1 matched, 1 check, 1 not on bill, 1 unread, 1 empty", StationText.summary(m))
        assertEquals("1: matched · Dolo 650 · batch B1", StationText.slotLine(m.slot(1)!!))
        assertEquals("5: empty", StationText.slotLine(m.slot(5)!!))
        assertEquals("check", m.slot(2)!!.chip().label)
    }

    @Test
    fun chipsFollowTheVerdictsTheServerCanGive() {
        fun chip(state: String, verdict: String) = SlotChip.entries.first { c ->
            MatSlot(1, 1, state, "", "", verdict, "", "", "", "", "", emptyList(), null, "").chip() == c
        }
        assertEquals(SlotChip.CHECK, chip("read", "ambiguous"))
        assertEquals(SlotChip.NOT_ON_BILL, chip("read", "unmatched"))
        assertEquals(SlotChip.UNREAD, chip("read", "unread"))
        assertEquals(SlotChip.PENDING, chip("read", ""))
        assertEquals(SlotChip.PENDING, chip("", ""))
    }

    @Test
    fun theMatIdIsEncodedInThePath() {
        shop.enqueue(json(200, """{"matId":"a b","layout":"a4-6","state":"done","slots":[],"summary":{}}"""))
        val m = api().mat("a b/c")
        assertEquals("/station/mat/a%20b%2Fc", shop.takeRequest().url.encodedPath)
        assertTrue(m.done)
    }
}
