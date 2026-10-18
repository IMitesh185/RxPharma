package com.rxpharma.scanner.capture

import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToInt

/** What the camera was doing on its own just before the shot (read from the live preview's results). */
data class Observed(val exposureTimeNs: Long, val iso: Int, val focusDiopters: Float)

/** The camera settings for one burst, worked out from the profile (see [planCapture]). */
data class CapturePlan(
    val strategy: Strategy,
    /** Fixed exposure time and ISO (strategy A only). */
    val exposureTimeNs: Long?,
    val iso: Int?,
    val aeLock: Boolean,
    val aeCompIndex: Int,
    val aeCompEv: Double,
    /** "manual" (focus distance fixed), "locked" (autofocus held) or "continuous". */
    val afMode: String,
    val focusDiopters: Float?,
)

object CapturePlanner {
    /** Longest exposure strategy A allows before ISO is raised instead, so a hand-held shot is not smeared. */
    const val HAND_HELD_LIMIT_NS = 8_000_000L        // 1/125 s

    /** Exposure bias (EV) per torch setting: a bare torch close to foil over-exposes, crossed polariser film eats light. */
    fun evBias(torch: TorchPolicy): Double = when (torch) {
        TorchPolicy.OFF -> 0.0
        TorchPolicy.ON -> -0.5
        TorchPolicy.POLARISER -> 0.5
    }
}

/**
 * The settings to shoot with. A needs what the camera chose on its own ([observed]) to start from;
 * when that is missing, or focus cannot be read, the plan falls back to B (or C), so the
 * returned [CapturePlan.strategy] is the one really used.
 */
fun planCapture(profile: CapabilityProfile, strategy: Strategy, torch: TorchPolicy, observed: Observed?): CapturePlan {
    val bias = CapturePlanner.evBias(torch)
    var use = strategy
    if (use == Strategy.A && (observed == null || observed.exposureTimeNs <= 0 || observed.iso <= 0 || observed.focusDiopters <= 0f)) {
        use = if (profile.aeLockAvailable) Strategy.B else Strategy.C
    }
    if (use == Strategy.B && !profile.aeLockAvailable) use = Strategy.C
    return when (use) {
        Strategy.A -> {
            val seen = observed!!
            val product = seen.exposureTimeNs.toDouble() * seen.iso * 2.0.pow(bias)
            val cap = CapturePlanner.HAND_HELD_LIMIT_NS.coerceIn(profile.exposureTimeMinNs, profile.exposureTimeMaxNs)
            var time = min(max(seen.exposureTimeNs, profile.exposureTimeMinNs), cap)
            var iso = product / time
            if (iso > profile.isoMax) {
                iso = profile.isoMax.toDouble()
                time = (product / iso).toLong().coerceIn(profile.exposureTimeMinNs, profile.exposureTimeMaxNs)
            }
            CapturePlan(
                Strategy.A, time, iso.roundToInt().coerceIn(profile.isoMin, profile.isoMax), aeLock = false,
                aeCompIndex = 0, aeCompEv = 0.0, afMode = "manual", focusDiopters = min(seen.focusDiopters, profile.minFocusDistance),
            )
        }
        Strategy.B -> {
            val index = if (profile.hasExposureCompensation) (bias / profile.aeCompStep).roundToInt().coerceIn(profile.aeCompMinIndex, profile.aeCompMaxIndex) else 0
            CapturePlan(Strategy.B, null, null, aeLock = true, aeCompIndex = index, aeCompEv = index * profile.aeCompStep, afMode = "locked", focusDiopters = null)
        }
        Strategy.C -> CapturePlan(Strategy.C, null, null, aeLock = false, aeCompIndex = 0, aeCompEv = 0.0, afMode = "continuous", focusDiopters = null)
    }
}
