package com.rxpharma.scanner.mat

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MatLayoutsTest {
    @Test
    fun theTwoSheetsMatchTheBackendGeometry() {
        val a4 = MatLayouts.A4_6
        assertEquals("a4-6", a4.name)
        assertEquals(6, a4.slots)
        assertEquals(2, a4.cols); assertEquals(3, a4.rows)
        assertEquals(297.0, a4.widthMm, 0.0); assertEquals(210.0, a4.heightMm, 0.0)
        assertEquals(listOf(0, 1, 2, 3), a4.markerIds)
        val a3 = MatLayouts.A3_20
        assertEquals(20, a3.slots)
        assertEquals(5, a3.cols); assertEquals(4, a3.rows)
        assertEquals(420.0, a3.widthMm, 0.0); assertEquals(297.0, a3.heightMm, 0.0)
        assertEquals(listOf(4, 5, 6, 7), a3.markerIds)
        assertEquals(a4, MatLayouts.byName("a4-6"))
        assertNull(MatLayouts.byName("a5"))
    }

    @Test
    fun markersAreTwentyMillimetresTenFromTheSheetEdges() {
        val a4 = MatLayouts.A4_6
        assertEquals(listOf(Pt(10.0, 10.0), Pt(30.0, 10.0), Pt(30.0, 30.0), Pt(10.0, 30.0)), a4.markerCornersMm(0))
        assertEquals(listOf(Pt(267.0, 10.0), Pt(287.0, 10.0), Pt(287.0, 30.0), Pt(267.0, 30.0)), a4.markerCornersMm(1))
        assertEquals(listOf(Pt(267.0, 180.0), Pt(287.0, 180.0), Pt(287.0, 200.0), Pt(267.0, 200.0)), a4.markerCornersMm(2))
        assertEquals(listOf(Pt(10.0, 180.0), Pt(30.0, 180.0), Pt(30.0, 200.0), Pt(10.0, 200.0)), a4.markerCornersMm(3))
    }

    @Test
    fun slotsAreEqualCellsOfTheAreaBetweenTheMarkerRowsNumberedRowMajor() {
        val a4 = MatLayouts.A4_6
        val s1 = a4.slotCornersMm(1)
        assertEquals(Pt(10.0, 34.0), s1[0])
        assertEquals(138.5, s1[1].x - s1[0].x, 1e-9)
        assertEquals(142.0 / 3, s1[3].y - s1[0].y, 1e-9)
        assertEquals(Pt(148.5, 34.0), a4.slotCornersMm(2)[0])
        assertEquals(34.0 + 142.0 / 3, a4.slotCornersMm(3)[0].y, 1e-9)
        assertEquals(287.0, a4.slotCornersMm(6)[2].x, 1e-9)
        assertEquals(176.0, a4.slotCornersMm(6)[2].y, 1e-9)
        val a3 = MatLayouts.A3_20
        assertEquals(80.0, a3.slotCornersMm(1)[1].x - a3.slotCornersMm(1)[0].x, 1e-9)
        assertEquals(57.25, a3.slotCornersMm(1)[3].y - a3.slotCornersMm(1)[0].y, 1e-9)
        assertEquals(Pt(10.0 + 80.0, 34.0), a3.slotCornersMm(2)[0])
        assertEquals(Pt(10.0, 34.0 + 57.25), a3.slotCornersMm(6)[0])
        assertEquals(Pt(410.0, 263.0), a3.slotCornersMm(20)[2])
    }
}

class MatGuideTest {
    private val a4 = MatLayouts.A4_6

    /** The four markers of [layout] as a camera [pxPerMm] above, the sheet's top-left at [origin], stretched [sy] vertically. */
    private fun markers(layout: MatLayout = a4, pxPerMm: Double, origin: Pt, sy: Double = 1.0, skip: Set<Int> = emptySet()) =
        layout.markerIds.mapIndexedNotNull { i, id ->
            if (id in skip) null
            else DetectedMarker(id, layout.markerCornersMm(i).map { Pt(origin.x + it.x * pxPerMm, origin.y + it.y * pxPerMm * sy) })
        }

    private val frameW = 1280
    private val frameH = 960
    private val centred = Pt(46.0, 60.0)

    @Test
    fun noMarkersSaysSoAndAsksToAim() {
        val g = MatGuide.assess(emptyList(), a4, frameW, frameH)
        assertEquals("Detected 0/4 markers", g.headline)
        assertFalse(g.ready)
        assertEquals(TextQuality.UNKNOWN, g.textQuality)
    }

    @Test
    fun fourMarkersCloseEnoughAreReady() {
        val g = MatGuide.assess(markers(pxPerMm = 4.0, origin = centred), a4, frameW, frameH, stillScale = 4.0)
        assertEquals("Detected 4/4 markers", g.headline)
        assertEquals(4, g.markersFound)
        assertEquals(16.0, g.pxPerMm, 1e-6)
        assertEquals(32.0, g.textPx, 1e-6)
        assertEquals(TextQuality.GOOD, g.textQuality)
        assertTrue(g.hint, g.ready)
        assertEquals("Ready.", g.hint)
        assertTrue(g.inFrame)
        assertTrue("fill ${g.fill}", g.fill > 0.5)
        assertTrue(g.tiltDeg < 0.5)
    }

    @Test
    fun textHeightIsPxPerMmTimesTwoMillimetresScaledToTheStill() {
        val m = markers(pxPerMm = 4.0, origin = centred)
        assertEquals(8.0, MatGuide.assess(m, a4, frameW, frameH, 1.0).textPx, 1e-6)
        assertEquals(24.0, MatGuide.assess(m, a4, frameW, frameH, 3.0).textPx, 1e-6)
    }

    @Test
    fun belowTwentyPixelsOfTextIsTooFarAndNotReady() {
        val g = MatGuide.assess(markers(pxPerMm = 4.0, origin = centred), a4, frameW, frameH, stillScale = 2.0)   // 16 px
        assertEquals(TextQuality.TOO_SMALL, g.textQuality)
        assertFalse(g.ready)
        assertTrue(g.hint, g.hint.startsWith("Too far"))
        assertTrue(g.hint, g.hint.contains("16 px"))
    }

    @Test
    fun betweenTwentyAndThirtyIsReadableButAsksForCloser() {
        val g = MatGuide.assess(markers(pxPerMm = 4.0, origin = centred), a4, frameW, frameH, stillScale = 3.0)   // 24 px
        assertEquals(TextQuality.OK, g.textQuality)
        assertTrue(g.ready)
        assertTrue(g.hint, g.hint.contains("24 px"))
        assertEquals(TextQuality.OK, MatGuide.assess(markers(pxPerMm = 4.0, origin = centred), a4, frameW, frameH, 20.0 / 8.0).textQuality)
        assertEquals(TextQuality.GOOD, MatGuide.assess(markers(pxPerMm = 4.0, origin = centred), a4, frameW, frameH, 30.0 / 8.0).textQuality)
    }

    @Test
    fun threeMarkersAreCountedButNotReady() {
        val g = MatGuide.assess(markers(pxPerMm = 4.0, origin = centred, skip = setOf(3)), a4, frameW, frameH, stillScale = 4.0)
        assertEquals("Detected 3/4 markers", g.headline)
        assertFalse(g.ready)
        assertTrue(g.hint, g.hint.contains("four"))
        assertTrue(g.fill > 0.5)                      // the missing corner is estimated
        assertEquals(setOf(0, 1, 2), g.foundIds)
    }

    @Test
    fun oneOrTwoMarkersOnlyAskForTheRest() {
        val g = MatGuide.assess(markers(pxPerMm = 4.0, origin = centred, skip = setOf(2, 3)), a4, frameW, frameH, stillScale = 4.0)
        assertEquals("Detected 2/4 markers", g.headline)
        assertFalse(g.ready)
        assertEquals(32.0, g.textPx, 1e-6)
    }

    @Test
    fun aMatPartlyOutOfTheFrameIsCutOff() {
        val g = MatGuide.assess(markers(pxPerMm = 4.0, origin = Pt(300.0, 60.0)), a4, frameW, frameH, stillScale = 4.0)
        assertFalse(g.inFrame)
        assertFalse(g.ready)
        assertTrue(g.hint, g.hint.contains("cut off"))
    }

    @Test
    fun aSmallMatInTheFrameAsksToMoveCloser() {
        val g = MatGuide.assess(markers(pxPerMm = 1.5, origin = Pt(100.0, 100.0)), a4, frameW, frameH, stillScale = 10.0)   // text 30 px on the still
        assertEquals(TextQuality.GOOD, g.textQuality)
        assertTrue("fill ${g.fill}", g.fill < MatGuide.MIN_FILL)
        assertFalse(g.ready)
        assertTrue(g.hint, g.hint.contains("closer"))
    }

    @Test
    fun aPhoneHeldAtAnAngleIsTold() {
        val g = MatGuide.assess(markers(pxPerMm = 4.0, origin = Pt(46.0, 20.0), sy = 0.8), a4, frameW, frameH, stillScale = 4.0)
        assertEquals(36.87, g.tiltDeg, 0.1)
        assertFalse(g.ready)
        assertTrue(g.hint, g.hint.contains("flat"))
        val slight = MatGuide.assess(markers(pxPerMm = 4.0, origin = Pt(46.0, 40.0), sy = 0.98), a4, frameW, frameH, stillScale = 4.0)
        assertTrue(slight.tiltDeg < 12)
        assertTrue(slight.ready)
    }

    @Test
    fun theA3MatIsJudgedByItsOwnMarkers() {
        val a3 = MatLayouts.A3_20
        val g = MatGuide.assess(markers(a3, pxPerMm = 2.8, origin = Pt(40.0, 60.0)), a3, frameW, frameH, stillScale = 5.0)
        assertEquals(4, g.markersFound)
        assertTrue(g.hint, g.ready)
        // A4 ids on an A3 layout are not its markers
        assertEquals(0, MatGuide.assess(markers(a4, pxPerMm = 4.0, origin = centred), a3, frameW, frameH).markersFound)
    }

    @Test
    fun theOverlayLaysTheSlotsOverTheMarkers() {
        val m = markers(pxPerMm = 4.0, origin = centred)
        val quads = MatGuide.overlay(m, a4)!!
        assertEquals(6, quads.size)
        val s1 = quads[0]
        assertEquals(1, s1.slot)
        assertEquals(46.0 + 10 * 4, s1.corners[0].x, 1e-6)
        assertEquals(60.0 + 34 * 4, s1.corners[0].y, 1e-6)
        assertTrue(quads[1].corners[0].x > s1.corners[1].x - 1e-6)            // slot 2 is right of slot 1
        assertTrue(quads[2].corners[0].y > s1.corners[3].y - 1e-6)            // slot 3 is below slot 1
        assertEquals(quads[5].corners[2].x, 46.0 + 287 * 4, 1e-6)
    }

    @Test
    fun theOverlayWorksWithThreeMarkersAndNotWithTwo() {
        assertNotNull(MatGuide.overlay(markers(pxPerMm = 4.0, origin = centred, skip = setOf(1)), a4))
        val three = MatGuide.overlay(markers(pxPerMm = 4.0, origin = centred, skip = setOf(1)), a4)!!
        assertEquals(46.0 + 10 * 4, three[0].corners[0].x, 1e-3)
        assertNull(MatGuide.overlay(markers(pxPerMm = 4.0, origin = centred, skip = setOf(1, 2)), a4))
    }

    @Test
    fun theOverlayFollowsAMatTurnedOnItsSide() {
        // sheet turned 90 degrees clockwise: mat (x, y) -> image (H - y, x) scaled
        val k = 3.0
        val m = a4.markerIds.mapIndexed { i, id ->
            DetectedMarker(id, a4.markerCornersMm(i).map { Pt(600.0 - it.y * k, 100.0 + it.x * k) })
        }
        val quads = MatGuide.overlay(m, a4)!!
        val corner = a4.slotCornersMm(1)[0]
        assertEquals(600.0 - corner.y * k, quads[0].corners[0].x, 1e-6)
        assertEquals(100.0 + corner.x * k, quads[0].corners[0].y, 1e-6)
    }

    @Test
    fun framePointsAreTurnedUpright() {
        val p = Pt(10.0, 20.0)
        assertEquals(Pt(10.0, 20.0), FrameRotation.point(p, 640, 480, 0))
        assertEquals(Pt(460.0, 10.0), FrameRotation.point(p, 640, 480, 90))
        assertEquals(Pt(630.0, 460.0), FrameRotation.point(p, 640, 480, 180))
        assertEquals(Pt(20.0, 630.0), FrameRotation.point(p, 640, 480, 270))
        assertEquals(480 to 640, FrameRotation.size(640, 480, 90))
        assertEquals(640 to 480, FrameRotation.size(640, 480, 180))
        val m = DetectedMarker(1, listOf(Pt(0.0, 0.0), Pt(10.0, 0.0), Pt(10.0, 10.0), Pt(0.0, 10.0)))
        val turned = FrameRotation.markers(listOf(m), 640, 480, 90).single()
        assertEquals(1, turned.id)
        assertEquals(Pt(480.0, 0.0), turned.corners[0])          // its own first corner stays first
    }
}
