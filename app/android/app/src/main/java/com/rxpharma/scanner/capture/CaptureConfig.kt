package com.rxpharma.scanner.capture

import com.rxpharma.scanner.shop.ShopApi
import org.json.JSONObject

/**
 * The torch while a photo is taken. [POLARISER] is the same hardware setting as [ON], but means
 * the user's crossed polariser film is fitted over the torch and lens (it cuts glare off foil);
 * it is recorded as "polariser" so a trial can compare it with a bare torch.
 */
enum class TorchPolicy(val wire: String, val label: String) {
    OFF("off", "Torch off"),
    ON("on", "Torch on"),
    POLARISER("polariser", "Torch + polariser film");

    val torchOn: Boolean get() = this != OFF

    /** What the screen reminds the person of, if anything. */
    val reminder: String?
        get() = if (this == POLARISER) "Fit the crossed polariser film over the torch and lens." else null

    companion object {
        fun of(wire: String?): TorchPolicy = entries.firstOrNull { it.wire == wire } ?: OFF
    }
}

/** The light the strips were photographed under, noted for the trial log. */
enum class Lighting(val wire: String, val label: String) {
    UNSET("", "Not set"), DAYLIGHT("daylight", "Daylight"), TUBE("tube", "Tube light"), LED("led", "LED"), DIM("dim", "Dim");

    companion object {
        fun of(wire: String?): Lighting = entries.firstOrNull { it.wire == wire } ?: UNSET
    }
}

/** The person's capture choices, kept on the phone. */
data class CaptureConfig(
    val torch: TorchPolicy = TorchPolicy.OFF,
    val trial: Boolean = false,
    val lighting: Lighting = Lighting.UNSET,
    val burst: Int = DEFAULT_BURST,
) {
    companion object {
        const val DEFAULT_BURST = 3
        const val MAX_BURST = 5
    }
}

/** Where settings live; backed by SharedPreferences on the phone, a map in tests. */
interface KeyValueStore {
    fun getString(key: String, default: String): String
    fun putString(key: String, value: String)
    fun getBoolean(key: String, default: Boolean): Boolean
    fun putBoolean(key: String, value: Boolean)
    fun getInt(key: String, default: Int): Int
    fun putInt(key: String, value: Int)
}

class CaptureSettingsStore(private val store: KeyValueStore) {
    fun load(): CaptureConfig = CaptureConfig(
        torch = TorchPolicy.of(store.getString(TORCH, "")),
        trial = store.getBoolean(TRIAL, false),
        lighting = Lighting.of(store.getString(LIGHTING, "")),
        burst = store.getInt(BURST, CaptureConfig.DEFAULT_BURST).coerceIn(1, CaptureConfig.MAX_BURST),
    )

    fun save(config: CaptureConfig) {
        store.putString(TORCH, config.torch.wire)
        store.putBoolean(TRIAL, config.trial)
        store.putString(LIGHTING, config.lighting.wire)
        store.putInt(BURST, config.burst.coerceIn(1, CaptureConfig.MAX_BURST))
    }

    private companion object {
        const val TORCH = "torch"
        const val TRIAL = "trial"
        const val LIGHTING = "lighting"
        const val BURST = "burst"
    }
}

/** The capture details sent with every scan (the contract's CaptureMeta). */
data class CaptureMeta(
    val deviceModel: String = "",
    val androidApi: Int = 0,
    val appVersion: String = "",
    val profile: String = "",
    val strategy: Strategy = Strategy.C,
    val torch: TorchPolicy = TorchPolicy.OFF,
    val exposureTimeNs: Long = 0,
    val iso: Int = 0,
    val exposureCompensation: Double = 0.0,
    val aeLocked: Boolean = false,
    val afMode: String = "",
    val width: Int = 0,
    val height: Int = 0,
    val stripsPerPhoto: Int = 1,
    val slot: Int = 0,
    val attempt: Int = 1,
    val lighting: Lighting = Lighting.UNSET,
    val sharpness: Double = 0.0,
    val glare: Double = 0.0,
    val burst: Int = 1,
    val burstPick: Int = 0,
    val reader: String = "phone",
    val trial: Boolean = false,
) {
    fun toJson(): JSONObject = JSONObject()
        .put("deviceModel", deviceModel).put("androidApi", androidApi).put("appVersion", appVersion)
        .put("profile", profile).put("strategy", strategy.code).put("torch", torch.wire)
        .put("exposureTimeNs", exposureTimeNs).put("iso", iso).put("exposureCompensation", exposureCompensation)
        .put("aeLocked", aeLocked).put("afMode", afMode).put("width", width).put("height", height)
        .put("stripsPerPhoto", stripsPerPhoto).put("slot", slot).put("attempt", attempt)
        .put("lighting", lighting.wire).put("sharpness", sharpness).put("glare", glare)
        .put("burst", burst).put("burstPick", burstPick).put("reader", reader).put("trial", trial)

    /** The value of the X-Capture-Meta header: this JSON, URL-encoded. */
    fun toHeader(): String = ShopApi.encodeMeta(toJson())
}
