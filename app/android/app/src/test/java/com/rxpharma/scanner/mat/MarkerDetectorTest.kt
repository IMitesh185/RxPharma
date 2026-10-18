package com.rxpharma.scanner.mat

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class MarkerDetectorTest {
    private val detector = MarkerDetector(maxSide = 1000)

    private fun assertCorners(expected: List<Pt>, found: DetectedMarker, tolerance: Double = 3.0) {
        for (i in 0 until 4) {
            val d = expected[i].dist(found.corners[i])
            assertTrue("marker ${found.id} corner $i is ${"%.1f".format(d)} px off: expected ${expected[i]}, got ${found.corners[i]}", d <= tolerance)
        }
    }

    @Test
    fun everyMatMarkerIsFoundUprightWithItsCornersInPrintedOrder() {
        for (id in ArucoDictionary.ids) {
            val quad = MarkerImages.square(320.0, 240.0, 72.0, 0.0)
            val found = detector.detect(MarkerImages.render(640, 480, listOf(id to quad)))
            assertEquals("id $id", listOf(id), found.map { it.id })
            assertCorners(quad, found.single())
        }
    }

    @Test
    fun aMarkerTurnedAnyWayIsStillRecognisedAndItsCornersStayInPrintedOrder() {
        for (id in listOf(0, 3, 5, 7)) for (degrees in listOf(90.0, 180.0, 270.0, 20.0, 137.0, -33.0)) {
            val quad = MarkerImages.square(300.0, 250.0, 80.0, degrees)
            val found = detector.detect(MarkerImages.render(640, 480, listOf(id to quad)))
            assertEquals("id $id at $degrees", listOf(id), found.map { it.id })
            assertCorners(quad, found.single(), 3.5)
        }
    }

    @Test
    fun aTiltedMarkerSeenInPerspectiveIsFound() {
        val quad = MarkerImages.square(320.0, 240.0, 90.0, 12.0, topShrink = 0.82)
        val found = detector.detect(MarkerImages.render(640, 480, listOf(6 to quad), noise = 6))
        assertEquals(listOf(6), found.map { it.id })
        assertCorners(quad, found.single(), 4.0)
    }

    @Test
    fun allFourCornersOfAMatAreFoundWithUnevenLightAndNoise() {
        val layout = MatLayouts.A4_6
        val scale = 2.0
        val markers = layout.markerIds.mapIndexed { i, id -> id to layout.markerCornersMm(i).map { Pt(it.x * scale + 20, it.y * scale + 30) } }
        val found = detector.detect(MarkerImages.render(640, 480, markers, noise = 5))
        assertEquals(layout.markerIds, found.map { it.id })
        found.forEach { m -> assertCorners(markers.first { it.first == m.id }.second, m) }
    }

    @Test
    fun theA3MatMarkersAreFoundToo() {
        val layout = MatLayouts.A3_20
        val scale = 2.0
        val markers = layout.markerIds.mapIndexed { i, id -> id to layout.markerCornersMm(i).map { Pt(it.x * scale + 10, it.y * scale + 10) } }
        val found = detector.detect(MarkerImages.render(860, 620, markers))
        assertEquals(layout.markerIds, found.map { it.id })
    }

    @Test
    fun threeOfFourMarkersAreReportedAsThree() {
        val layout = MatLayouts.A4_6
        val markers = layout.markerIds.mapIndexed { i, id -> id to layout.markerCornersMm(i).map { Pt(it.x * 2 + 20, it.y * 2 + 30) } }
        val found = detector.detect(MarkerImages.render(640, 480, markers.filter { it.first != 3 }))
        assertEquals(listOf(0, 1, 2), found.map { it.id })
    }

    @Test
    fun aBlankSheetHasNoMarkers() {
        assertTrue(detector.detect(MarkerImages.render(640, 480, emptyList())).isEmpty())
        assertTrue(detector.detect(LumaFrame(640, 480, ByteArray(640 * 480))).isEmpty())
        assertTrue(detector.detect(LumaFrame(640, 480, ByteArray(640 * 480) { 255.toByte() })).isEmpty())
    }

    @Test
    fun textureAndSquaresThatAreNotMarkersAreIgnored() {
        val w = 640
        val h = 480
        val data = ByteArray(w * h) { 235.toByte() }
        fun fill(x0: Int, y0: Int, x1: Int, y1: Int, v: Int) { for (y in y0 until y1) for (x in x0 until x1) data[y * w + x] = v.toByte() }
        fill(100, 100, 190, 190, 20)                // a solid black square
        fill(300, 100, 360, 104, 20)                // a text-like bar
        for (i in 0 until 8) fill(300 + i * 12, 200, 306 + i * 12, 230, 20)       // "letters"
        fill(400, 300, 480, 380, 20); fill(412, 312, 468, 368, 235)                // an empty square ring
        assertTrue(detector.detect(LumaFrame(w, h, data)).isEmpty())
    }

    @Test
    fun aMarkerNotInTheDictionaryIsRejected() {
        val quad = MarkerImages.square(320.0, 240.0, 80.0, 0.0)
        for (bits in listOf(0xFFFF, 0x0000, 0x1234)) {
            if (ArucoDictionary.match(bits) != null) continue
            assertTrue("bits $bits", detector.detect(MarkerImages.renderBits(640, 480, bits, quad)).isEmpty())
        }
    }

    @Test
    fun theDictionaryRotationsAreConsistentQuarterTurns() {
        for (id in ArucoDictionary.ids) {
            var g = ArucoDictionary.grid(id)
            for (turn in 0 until 4) {
                var code = 0
                for (r in 0 until 4) for (c in 0 until 4) code = (code shl 1) or g[r][c]
                assertEquals("id $id turn $turn", ArucoDictionary.code(id, turn), code)
                assertEquals(id to turn, ArucoDictionary.match(code))
                g = Array(4) { r -> IntArray(4) { c -> g[3 - c][r] } }
            }
        }
    }

    @Test
    fun theFrameCanBeLargerThanTheDetectorWorkingSizeAndCornersComeBackInFramePixels() {
        val big = MarkerImages.square(1000.0, 700.0, 200.0, 15.0)
        val found = MarkerDetector(maxSide = 640).detect(MarkerImages.render(1600, 1200, listOf(2 to big)))
        assertEquals(listOf(2), found.map { it.id })
        assertCorners(big, found.single(), 6.0)
    }
}
