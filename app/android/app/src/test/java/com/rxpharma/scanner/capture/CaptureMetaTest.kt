package com.rxpharma.scanner.capture

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.URLDecoder

private class MapStore : KeyValueStore {
    val map = HashMap<String, Any>()
    override fun getString(key: String, default: String) = map[key] as? String ?: default
    override fun putString(key: String, value: String) { map[key] = value }
    override fun getBoolean(key: String, default: Boolean) = map[key] as? Boolean ?: default
    override fun putBoolean(key: String, value: Boolean) { map[key] = value }
    override fun getInt(key: String, default: Int) = map[key] as? Int ?: default
    override fun putInt(key: String, value: Int) { map[key] = value }
}

class CaptureMetaTest {
    private val meta = CaptureMeta(
        deviceModel = "Pixel 7 Pro", androidApi = 34, appVersion = "0.1.0", profile = "pixel-7-pro-cam0-0a1b2c3d",
        strategy = Strategy.A, torch = TorchPolicy.POLARISER, exposureTimeNs = 4_000_000, iso = 200, exposureCompensation = -0.5,
        aeLocked = true, afMode = "manual", width = 4000, height = 3000, stripsPerPhoto = 6, slot = 3, attempt = 2,
        lighting = Lighting.TUBE, sharpness = 812.5, glare = 0.031, burst = 3, burstPick = 2, reader = "pc", trial = true,
    )

    @Test
    fun theJsonCarriesEveryFieldOfTheContract() {
        val o = meta.toJson()
        val expected = listOf(
            "deviceModel", "androidApi", "appVersion", "profile", "strategy", "torch", "exposureTimeNs", "iso", "exposureCompensation",
            "aeLocked", "afMode", "width", "height", "stripsPerPhoto", "slot", "attempt", "lighting", "sharpness", "glare",
            "burst", "burstPick", "reader", "trial",
        )
        assertEquals(expected.toSet(), o.keys().asSequence().toSet())
        assertEquals("A", o.getString("strategy"))
        assertEquals("polariser", o.getString("torch"))
        assertEquals("tube", o.getString("lighting"))
        assertEquals("pc", o.getString("reader"))
        assertEquals(4_000_000L, o.getLong("exposureTimeNs"))
        assertEquals(-0.5, o.getDouble("exposureCompensation"), 1e-9)
        assertTrue(o.getBoolean("trial"))
        assertTrue(o.getBoolean("aeLocked"))
        assertEquals(2, o.getInt("burstPick"))
    }

    @Test
    fun theHeaderIsTheUrlEncodedJson() {
        val header = meta.toHeader()
        assertFalse(header, header.contains(' ') || header.contains('{') || header.contains('"') || header.contains('+'))
        assertTrue(header.contains("Pixel%207%20Pro"))
        val back = JSONObject(URLDecoder.decode(header, "UTF-8"))
        assertEquals("Pixel 7 Pro", back.getString("deviceModel"))
        assertEquals(meta.toJson().toString(), back.toString())
    }

    @Test
    fun defaultsAreHonestAboutTheUnknown() {
        val o = CaptureMeta().toJson()
        assertEquals("off", o.getString("torch"))
        assertEquals("", o.getString("lighting"))
        assertEquals("C", o.getString("strategy"))
        assertFalse(o.getBoolean("trial"))
        assertEquals("phone", o.getString("reader"))
    }

    @Test
    fun settingsSurviveARestartAndStayInRange() {
        val store = MapStore()
        val settings = CaptureSettingsStore(store)
        assertEquals(CaptureConfig(), settings.load())
        settings.save(CaptureConfig(torch = TorchPolicy.POLARISER, trial = true, lighting = Lighting.DIM, burst = 4))
        val again = CaptureSettingsStore(store).load()
        assertEquals(TorchPolicy.POLARISER, again.torch)
        assertTrue(again.trial)
        assertEquals(Lighting.DIM, again.lighting)
        assertEquals(4, again.burst)
        store.putInt("burst", 99)
        assertEquals(CaptureConfig.MAX_BURST, settings.load().burst)
        store.putString("torch", "nonsense")
        assertEquals(TorchPolicy.OFF, settings.load().torch)
    }

    @Test
    fun polariserIsTheSameHardwareAsOnButSaysToFitTheFilm() {
        assertTrue(TorchPolicy.ON.torchOn)
        assertTrue(TorchPolicy.POLARISER.torchOn)
        assertFalse(TorchPolicy.OFF.torchOn)
        assertTrue(TorchPolicy.POLARISER.reminder!!.contains("polariser"))
        assertEquals(null, TorchPolicy.ON.reminder)
        assertEquals("polariser", TorchPolicy.POLARISER.wire)
    }
}
