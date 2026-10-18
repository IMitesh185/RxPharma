package com.rxpharma.scanner.capture

import java.util.zip.CRC32

/** How a shot is taken, from most to least control (see [chooseStrategy]). */
enum class Strategy(val code: String, val title: String) {
    /** Full manual: exposure time, ISO and focus distance fixed. */
    A("A", "Manual exposure and focus"),

    /** Automatic exposure, locked (AE lock) with focus locked, and an exposure compensation. */
    B("B", "Locked auto exposure and focus"),

    /** Plain automatic camera: nothing to lock on this phone. */
    C("C", "Plain auto"),
}

/**
 * What the back camera can do, read once from Camera2 `CameraCharacteristics` (see
 * [Camera2Capabilities]). Pure data, so strategy choice is tested without a phone.
 * Exposure times are nanoseconds, ISO is the sensor sensitivity, exposure compensation
 * is in steps of [aeCompStep] EV, focus distance in dioptres (0 = fixed focus).
 */
data class CapabilityProfile(
    val id: String,
    val cameraId: String = "0",
    val hasFlash: Boolean = false,
    val aeLockAvailable: Boolean = false,
    val aeCompMinIndex: Int = 0,
    val aeCompMaxIndex: Int = 0,
    val aeCompStep: Double = 0.0,
    val manualSensor: Boolean = false,
    val exposureTimeMinNs: Long = 0,
    val exposureTimeMaxNs: Long = 0,
    val isoMin: Int = 0,
    val isoMax: Int = 0,
    val afModes: Set<Int> = emptySet(),
    val minFocusDistance: Float = 0f,
    val maxStillWidth: Int = 0,
    val maxStillHeight: Int = 0,
    /** The maximum-resolution sensor mode (Android 12+ phones with a 50-200 MP sensor); 0 when not exposed. */
    val maxResWidth: Int = 0,
    val maxResHeight: Int = 0,
) {
    val hasExposureCompensation: Boolean get() = aeCompMaxIndex > aeCompMinIndex && aeCompStep > 0.0
    val hasManualExposure: Boolean
        get() = manualSensor && exposureTimeMinNs > 0 && exposureTimeMaxNs >= exposureTimeMinNs && isoMin > 0 && isoMax >= isoMin
    val hasManualFocus: Boolean get() = AF_MODE_OFF in afModes && minFocusDistance > 0f
    val hasMaxResolutionMode: Boolean get() = maxResWidth > 0 && maxResHeight > 0

    /** The biggest still: the maximum-resolution mode when the phone has one. */
    val bestStillPixels: Long
        get() = maxOf(maxStillWidth.toLong() * maxStillHeight, maxResWidth.toLong() * maxResHeight)

    /** The text the id is a checksum of; identical hardware gives an identical id. */
    fun fingerprint(): String = listOf(
        hasFlash, aeLockAvailable, aeCompMinIndex, aeCompMaxIndex, aeCompStep, manualSensor, exposureTimeMinNs,
        exposureTimeMaxNs, isoMin, isoMax, afModes.sorted(), minFocusDistance, maxStillWidth, maxStillHeight, maxResWidth, maxResHeight,
    ).joinToString("|")

    companion object {
        const val AF_MODE_OFF = 0
        const val AF_MODE_AUTO = 1
        const val AF_MODE_CONTINUOUS_PICTURE = 4

        /** A short stable id: the phone model, the camera, and a checksum of everything the camera reported. */
        fun makeId(model: String, cameraId: String, capabilities: String): String {
            val crc = CRC32().apply { update(capabilities.toByteArray()) }.value
            val name = model.lowercase().replace(Regex("[^a-z0-9]+"), "-").trim('-').ifEmpty { "phone" }
            return "$name-cam$cameraId-%08x".format(crc)
        }
    }
}

/**
 * A: full manual when the sensor can be driven by hand (exposure time + ISO) and focus can be
 * fixed. B: when only the exposure can be locked (AE lock). C: otherwise, a plain auto camera.
 */
fun chooseStrategy(profile: CapabilityProfile): Strategy = when {
    profile.hasManualExposure && profile.hasManualFocus -> Strategy.A
    profile.aeLockAvailable -> Strategy.B
    else -> Strategy.C
}
