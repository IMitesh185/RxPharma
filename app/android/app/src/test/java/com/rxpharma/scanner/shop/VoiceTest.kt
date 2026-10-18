package com.rxpharma.scanner.shop

import android.speech.SpeechRecognizer
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class VoiceTest {
    // ---- what the speech service heard, made ready to send ---------------------

    @Test
    fun theFirstReadingIsTheWordsAndTheRestAreAlternatives() {
        val h = VoiceRules.heard(VoiceLang.MARATHI, listOf("ditor 5", "dytor 5", "dolo 650"), id = "utt-1")!!
        assertEquals("ditor 5", h.text)
        assertEquals(listOf("dytor 5", "dolo 650"), h.alternatives)
        assertEquals(VoiceLang.MARATHI, h.lang)
    }

    @Test
    fun blankAndRepeatedReadingsAreDroppedAndSpacesTidied() {
        val h = VoiceRules.heard(VoiceLang.HINDI, listOf("  ", "  dolo   650 ", "dolo 650", "", "crocin"), id = "utt-1")!!
        assertEquals("dolo 650", h.text)
        assertEquals(listOf("crocin"), h.alternatives)
    }

    @Test
    fun nothingUsableMeansNothingToSend() {
        assertNull(VoiceRules.heard(VoiceLang.HINDI, emptyList()))
        assertNull(VoiceRules.heard(VoiceLang.HINDI, listOf("", "   ")))
    }

    @Test
    fun readingsAreCutToWhatTheShopPcAccepts() {
        val long = "a".repeat(VoiceRules.TEXT_MAX + 50)
        val many = (1..10).map { "reading $it" }
        val h = VoiceRules.heard(VoiceLang.ENGLISH, listOf(long) + many, id = "utt-1")!!
        assertEquals(VoiceRules.TEXT_MAX, h.text.length)
        assertEquals(VoiceRules.ALTERNATIVES_MAX, h.alternatives.size)
    }

    @Test
    fun eachUtteranceGetsItsOwnIdAndARetryKeepsIt() {
        val a = VoiceRules.heard(VoiceLang.HINDI, listOf("dolo"))!!
        val b = VoiceRules.heard(VoiceLang.HINDI, listOf("dolo"))!!
        assertNotEquals(a.utteranceId, b.utteranceId)
        assertTrue(Regex("^[A-Za-z0-9-]{8,64}$").matches(a.utteranceId))
        assertEquals(a.utteranceId, a.copy().utteranceId)
    }

    @Test
    fun theBodyIsWhatTheShopPcExpects() {
        val o = Heard("utt-12345678", "ditor 5", VoiceLang.MARATHI, listOf("dytor 5")).body()
        assertEquals("utt-12345678", o.getString("utteranceId"))
        assertEquals("ditor 5", o.getString("text"))
        assertEquals("mr-IN", o.getString("lang"))
        assertEquals("dytor 5", o.getJSONArray("alternatives").getString(0))
    }

    @Test
    fun anUnknownLanguageFallsBackToHindiAndTheThreeAreNamed() {
        assertEquals(VoiceLang.HINDI, VoiceLang.of(null))
        assertEquals(VoiceLang.HINDI, VoiceLang.of("fr-FR"))
        assertEquals(VoiceLang.ENGLISH, VoiceLang.of("en-IN"))
        assertEquals(listOf("hi-IN", "mr-IN", "en-IN"), VoiceLang.entries.map { it.tag })
    }

    // ---- when the phone cannot hear --------------------------------------------

    @Test
    fun speechServiceErrorsBecomeThingsThePersonCanDo() {
        assertEquals(DictationError.NETWORK, DictationError.of(SpeechRecognizer.ERROR_NETWORK))
        assertEquals(DictationError.NETWORK, DictationError.of(SpeechRecognizer.ERROR_NETWORK_TIMEOUT))
        assertEquals(DictationError.NO_SPEECH, DictationError.of(SpeechRecognizer.ERROR_NO_MATCH))
        assertEquals(DictationError.NO_SPEECH, DictationError.of(SpeechRecognizer.ERROR_SPEECH_TIMEOUT))
        assertEquals(DictationError.BUSY, DictationError.of(SpeechRecognizer.ERROR_RECOGNIZER_BUSY))
        assertEquals(DictationError.NO_PERMISSION, DictationError.of(SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS))
        assertEquals(DictationError.LANGUAGE, DictationError.of(SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED))
        assertEquals(DictationError.LANGUAGE, DictationError.of(SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE))
        assertEquals(DictationError.OTHER, DictationError.of(SpeechRecognizer.ERROR_AUDIO))
        assertEquals(DictationError.OTHER, DictationError.of(999))
        assertTrue(DictationError.entries.all { it.message.isNotBlank() })
    }

    @Test
    fun theHintSaysWhetherTheShopPcIsAtTheCounter() {
        assertTrue(VoiceText.hint(StationMode.COUNTER, true).contains("at the counter"))
        assertTrue(VoiceText.hint(StationMode.IDLE, true).contains("not at the counter"))
        assertTrue(VoiceText.hint(StationMode.COUNTER, false).contains("can't be reached"))
        assertTrue(VoiceText.PRIVACY.contains("no recording is kept"))
    }
}

class VoiceApiTest {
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
            ShopServer(name = "SHOP-PC", hosts = listOf("127.0.0.1"), port = shop.port, certSha256 = pin, deviceId = "dev-1",
                deviceKey = "dev-1.secret", deviceName = "Counter phone", owner = "Ramesh", station = "main")
        },
        deviceApi = 1,
    )

    private fun json(code: Int, body: String) = MockResponse.Builder().code(code).body(body).build()

    private val heard = Heard("utt-12345678", "ditor 5", VoiceLang.HINDI, listOf("dytor 5"))

    @Test
    fun theWordsGoToTheShopPcWithThisPhonesKey() {
        shop.enqueue(json(200, """{"ok":true,"state":"queued"}"""))
        val answer = api().sendHeard(heard)
        val request = shop.takeRequest()
        assertEquals("POST", request.method)
        assertEquals("/voice/heard", request.url.encodedPath)
        assertEquals("Device dev-1.secret", request.headers["Authorization"])
        val body = JSONObject(request.body!!.utf8())
        assertEquals("ditor 5", body.getString("text"))
        assertEquals("hi-IN", body.getString("lang"))
        assertEquals("dytor 5", body.getJSONArray("alternatives").getString(0))
        assertTrue(answer.accepted)
    }

    @Test
    fun aRepeatThePcAlreadyHasIsStillAccepted() {
        shop.enqueue(json(200, """{"ok":true,"state":"duplicate"}"""))
        assertTrue(api().sendHeard(heard).accepted)
        assertFalse(HeardAnswer("too_fast").accepted)
    }

    @Test
    fun aBusyShopPcAndARefusalAreToldApart() {
        shop.enqueue(json(429, """{"ok":false,"message":"Too many requests. Wait a moment."}"""))
        val busy = runCatching { api().sendHeard(heard) }.exceptionOrNull() as ShopError
        assertEquals(ShopError.Kind.BUSY, busy.kind)

        shop.enqueue(json(422, """{"ok":false,"message":"The language must be hi-IN, mr-IN or en-IN."}"""))
        val refused = runCatching { api().sendHeard(heard) }.exceptionOrNull() as ShopError
        assertEquals(ShopError.Kind.REJECTED, refused.kind)
        assertTrue(refused.neverAccepted)
    }
}
