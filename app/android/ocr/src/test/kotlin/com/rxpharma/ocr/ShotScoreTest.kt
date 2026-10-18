package com.rxpharma.ocr

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ShotScoreTest {
    private val w = 400
    private val h = 300

    /** Dark "letters" (bars and blocks) on a mid-grey foil, so edges are crisp. */
    private fun sharp(): IntArray = IntArray(w * h) { i ->
        val x = i % w
        val y = i / w
        if ((x / 6 + y / 10) % 3 == 0) 40 else 190
    }

    private fun blur(src: IntArray, radius: Int): IntArray {
        var cur = src
        repeat(2) { pass ->
            val out = IntArray(cur.size)
            for (y in 0 until h) for (x in 0 until w) {
                var s = 0
                var n = 0
                for (d in -radius..radius) {
                    val xx = if (pass == 0) x + d else x
                    val yy = if (pass == 0) y else y + d
                    if (xx in 0 until w && yy in 0 until h) { s += cur[yy * w + xx]; n++ }
                }
                out[y * w + x] = s / n
            }
            cur = out
        }
        return cur
    }

    private fun blownOut(src: IntArray, fraction: Double): IntArray {
        val limit = (w * fraction).toInt()
        return IntArray(src.size) { i -> if (i % w < limit) 255 else src[i] }
    }

    @Test
    fun aSharpImageScoresFarAboveABlurredOne() {
        val a = ShotScore.assess(sharp(), w, h)
        val b = ShotScore.assess(blur(sharp(), 4), w, h)
        assertTrue("$a vs $b", a.sharpness > 10 * b.sharpness)
        assertTrue(a.sharpness > 500)
    }

    @Test
    fun glareIsTheShareOfSaturatedPixels() {
        assertEquals(0.0, ShotScore.assess(sharp(), w, h).glare, 1e-9)
        val g = ShotScore.assess(blownOut(sharp(), 0.25), w, h)
        assertEquals(0.25, g.glare, 0.03)
        assertEquals(1.0, ShotScore.glareRatio(IntArray(100) { 255 }, 10, 10), 1e-9)
        assertEquals(0.0, ShotScore.glareRatio(IntArray(100) { 249 }, 10, 10), 1e-9)
    }

    @Test
    fun largeImagesAreScoredOnAShrunkCopy() {
        val bw = 3000
        val bh = 2000
        val big = IntArray(bw * bh) { i -> if (((i % bw) / 40 + (i / bw) / 40) % 2 == 0) 30 else 200 }
        val s = ShotScore.assess(big, bw, bh)
        assertTrue(s.sharpness > 0)
        assertEquals(0.0, s.glare, 1e-9)
    }

    @Test
    fun luminanceWeighsChannels() {
        val l = ShotScore.luminance(intArrayOf(0xFFFFFFFF.toInt(), 0xFF000000.toInt(), 0xFFFF0000.toInt()))
        assertEquals(255, l[0]); assertEquals(0, l[1]); assertEquals(76, l[2])
    }

    @Test
    fun theSharpestCleanShotWins() {
        val scores = listOf(
            ShotScore.assess(blur(sharp(), 3), w, h),
            ShotScore.assess(sharp(), w, h),
            ShotScore.assess(blur(sharp(), 1), w, h),
        )
        val pick = ShotScore.pick(scores)!!
        assertEquals(1, pick.index)
        assertFalse(pick.allGlared)
    }

    @Test
    fun aGlaredShotLosesEvenWhenItIsTheSharpest() {
        val clean = ShotScore.assess(blur(sharp(), 1), w, h)
        val glared = ShotScore.assess(blownOut(sharp(), 0.4), w, h)
        assertTrue(glared.sharpness > clean.sharpness)
        val pick = ShotScore.pick(listOf(glared, clean))!!
        assertEquals(1, pick.index)
        assertFalse(pick.allGlared)
    }

    @Test
    fun whenEveryShotIsGlaredTheSharpestIsPickedAndFlagged() {
        val a = ShotScore.assess(blownOut(blur(sharp(), 2), 0.4), w, h)
        val b = ShotScore.assess(blownOut(sharp(), 0.4), w, h)
        val pick = ShotScore.pick(listOf(a, b))!!
        assertEquals(1, pick.index)
        assertTrue(pick.allGlared)
        assertNull(ShotScore.pick(emptyList()))
        assertNotNull(ShotScore.pick(listOf(a)))
    }
}
