package com.rxpharma.scanner.capture

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class CapabilityProfileTest {
    private fun profile(
        manual: Boolean = false, aeLock: Boolean = false, afModes: Set<Int> = setOf(0, 1, 4), minFocus: Float = 10f,
        exposure: LongRange = 100_000L..1_000_000_000L, iso: IntRange = 50..3200, comp: IntRange = -12..12,
    ) = CapabilityProfile(
        id = "fake", hasFlash = true, aeLockAvailable = aeLock, aeCompMinIndex = comp.first, aeCompMaxIndex = comp.last,
        aeCompStep = if (comp.last > comp.first) 1.0 / 6 else 0.0, manualSensor = manual,
        exposureTimeMinNs = exposure.first, exposureTimeMaxNs = exposure.last, isoMin = iso.first, isoMax = iso.last,
        afModes = afModes, minFocusDistance = minFocus, maxStillWidth = 4000, maxStillHeight = 3000,
    )

    @Test
    fun aFlagshipWithManualSensorAndFocusGetsFullManual() {
        assertEquals(Strategy.A, chooseStrategy(profile(manual = true, aeLock = true)))
        assertEquals(Strategy.A, chooseStrategy(profile(manual = true, aeLock = false)))
    }

    @Test
    fun withoutManualSensorButWithAeLockItIsB() {
        assertEquals(Strategy.B, chooseStrategy(profile(manual = false, aeLock = true)))
    }

    @Test
    fun manualSensorWithFixedFocusLensFallsToB() {
        assertEquals(Strategy.B, chooseStrategy(profile(manual = true, aeLock = true, minFocus = 0f)))
        assertEquals(Strategy.B, chooseStrategy(profile(manual = true, aeLock = true, afModes = setOf(1, 4))))
    }

    @Test
    fun brokenManualRangesCountAsNoManualSensor() {
        assertEquals(Strategy.B, chooseStrategy(profile(manual = true, aeLock = true, exposure = 0L..0L)))
        assertEquals(Strategy.C, chooseStrategy(profile(manual = true, aeLock = false, iso = 0..0)))
    }

    @Test
    fun aPlainPhoneIsC() {
        assertEquals(Strategy.C, chooseStrategy(profile()))
        assertEquals(Strategy.C, chooseStrategy(CapabilityProfile(id = "empty")))
    }

    @Test
    fun theIdIsStableAndTellsHardwareApart() {
        val a = profile(manual = true)
        val id1 = CapabilityProfile.makeId("SM-A525F", "0", a.fingerprint())
        assertEquals(id1, CapabilityProfile.makeId("SM-A525F", "0", a.copy().fingerprint()))
        assertTrue(id1, id1.startsWith("sm-a525f-cam0-"))
        assertNotEquals(id1, CapabilityProfile.makeId("SM-A525F", "0", profile(manual = false).fingerprint()))
        assertNotEquals(id1, CapabilityProfile.makeId("SM-A525F", "2", a.fingerprint()))
        assertTrue(CapabilityProfile.makeId("", "0", "x").startsWith("phone-cam0-"))
    }

    @Test
    fun maximumResolutionModeCountsForTheBiggestStill() {
        val p = profile().copy(maxResWidth = 8000, maxResHeight = 6000)
        assertTrue(p.hasMaxResolutionMode)
        assertEquals(48_000_000L, p.bestStillPixels)
        assertEquals(12_000_000L, profile().bestStillPixels)
    }
}

class CapturePlanTest {
    private val manualPhone = CapabilityProfile(
        id = "m", hasFlash = true, aeLockAvailable = true, aeCompMinIndex = -12, aeCompMaxIndex = 12, aeCompStep = 1.0 / 6,
        manualSensor = true, exposureTimeMinNs = 50_000, exposureTimeMaxNs = 500_000_000, isoMin = 50, isoMax = 1600,
        afModes = setOf(0, 1, 4), minFocusDistance = 10f,
    )
    private val bPhone = manualPhone.copy(manualSensor = false)
    private val cPhone = bPhone.copy(aeLockAvailable = false)

    @Test
    fun strategyAFixesExposureIsoAndFocusFromWhatTheCameraSettledOn() {
        val seen = Observed(exposureTimeNs = 4_000_000, iso = 200, focusDiopters = 8f)
        val plan = planCapture(manualPhone, Strategy.A, TorchPolicy.OFF, seen)
        assertEquals(Strategy.A, plan.strategy)
        assertEquals(4_000_000L, plan.exposureTimeNs)
        assertEquals(200, plan.iso)
        assertEquals("manual", plan.afMode)
        assertEquals(8f, plan.focusDiopters!!, 1e-6f)
    }

    @Test
    fun aLongAutoExposureIsShortenedAndTheIsoRaisedToKeepTheBrightness() {
        val seen = Observed(exposureTimeNs = 32_000_000, iso = 100, focusDiopters = 8f)
        val plan = planCapture(manualPhone, Strategy.A, TorchPolicy.OFF, seen)
        assertEquals(CapturePlanner.HAND_HELD_LIMIT_NS, plan.exposureTimeNs)
        assertEquals(400, plan.iso)
    }

    @Test
    fun whenIsoRunsOutTheExposureGrowsInstead() {
        val seen = Observed(exposureTimeNs = 100_000_000, iso = 1600, focusDiopters = 8f)
        val plan = planCapture(manualPhone, Strategy.A, TorchPolicy.OFF, seen)
        assertEquals(1600, plan.iso)
        assertEquals(100_000_000L, plan.exposureTimeNs)
    }

    @Test
    fun torchBiasShiftsTheExposure() {
        val seen = Observed(4_000_000, 200, 8f)
        val bare = planCapture(manualPhone, Strategy.A, TorchPolicy.ON, seen)
        val film = planCapture(manualPhone, Strategy.A, TorchPolicy.POLARISER, seen)
        assertTrue(bare.iso!! < 200)
        assertTrue(film.iso!! > 200)
    }

    @Test
    fun strategyAWithoutReadingsFallsBackToB() {
        assertEquals(Strategy.B, planCapture(manualPhone, Strategy.A, TorchPolicy.OFF, null).strategy)
        assertEquals(Strategy.B, planCapture(manualPhone, Strategy.A, TorchPolicy.OFF, Observed(4_000_000, 200, 0f)).strategy)
        assertEquals(Strategy.C, planCapture(cPhone, Strategy.A, TorchPolicy.OFF, null).strategy)
    }

    @Test
    fun strategyBLocksAeAndSetsCompensationInSteps() {
        val off = planCapture(bPhone, Strategy.B, TorchPolicy.OFF, null)
        assertTrue(off.aeLock)
        assertEquals(0, off.aeCompIndex)
        assertEquals("locked", off.afMode)
        val on = planCapture(bPhone, Strategy.B, TorchPolicy.ON, null)
        assertEquals(-3, on.aeCompIndex)                 // -0.5 EV at 1/6 EV per step
        assertEquals(-0.5, on.aeCompEv, 1e-9)
        assertEquals(3, planCapture(bPhone, Strategy.B, TorchPolicy.POLARISER, null).aeCompIndex)
    }

    @Test
    fun compensationStaysInsideTheCamerasRange() {
        val narrow = bPhone.copy(aeCompMinIndex = -1, aeCompMaxIndex = 1)
        assertEquals(1, planCapture(narrow, Strategy.B, TorchPolicy.POLARISER, null).aeCompIndex)
        val none = bPhone.copy(aeCompMinIndex = 0, aeCompMaxIndex = 0, aeCompStep = 0.0)
        assertEquals(0, planCapture(none, Strategy.B, TorchPolicy.POLARISER, null).aeCompIndex)
    }

    @Test
    fun strategyCChangesNothing() {
        val plan = planCapture(cPhone, Strategy.C, TorchPolicy.ON, null)
        assertEquals(Strategy.C, plan.strategy)
        assertEquals(false, plan.aeLock)
        assertEquals("continuous", plan.afMode)
        assertEquals(Strategy.C, planCapture(cPhone, Strategy.B, TorchPolicy.OFF, null).strategy)
    }
}
