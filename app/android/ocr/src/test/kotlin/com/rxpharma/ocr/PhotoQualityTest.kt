package com.rxpharma.ocr

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PhotoQualityTest {
    private fun image(name: String) = TestFixtures.image("strips/$name")

    private fun boxBlur(src: RgbImage, radius: Int): RgbImage {
        fun pass(input: IntArray, w: Int, h: Int, horizontal: Boolean): IntArray {
            val out = IntArray(input.size)
            for (y in 0 until h) for (x in 0 until w) {
                var r = 0; var g = 0; var b = 0; var n = 0
                for (d in -radius..radius) {
                    val xx = if (horizontal) x + d else x
                    val yy = if (horizontal) y else y + d
                    if (xx < 0 || yy < 0 || xx >= w || yy >= h) continue
                    val p = input[yy * w + xx]
                    r += (p shr 16) and 0xFF; g += (p shr 8) and 0xFF; b += p and 0xFF; n++
                }
                out[y * w + x] = (0xFF shl 24) or ((r / n) shl 16) or ((g / n) shl 8) or (b / n)
            }
            return out
        }
        val h1 = pass(src.argb, src.width, src.height, true)
        return RgbImage(src.width, src.height, pass(h1, src.width, src.height, false))
    }

    private fun map(src: RgbImage, f: (Int, Int, Int) -> Int) =
        RgbImage(src.width, src.height, IntArray(src.argb.size) { i ->
            val p = src.argb[i]
            f(i % src.width, (p shr 16) and 0xFF, p and 0xFFFFFF)
        })

    @Test
    fun sharpPhotosPass() {
        for (name in listOf("dolo_upright.png", "dolo_rot90.png", "azithral_large.png", "azithral_large_rot270.png")) {
            val q = PhotoQuality.assess(image(name))
            assertFalse("$name: $q", q.hopeless)
            assertNull("$name: $q", q.suspect)
            assertTrue("$name: $q", q.sharpness > 500)
        }
    }

    @Test
    fun theSoftButReadablePhotoIsNotRefused() {
        val q = PhotoQuality.assess(image("dolo_soft.jpg"))
        assertFalse(q.toString(), q.hopeless)
    }

    @Test
    fun aHeavyBlurIsHopelessAndSaysSo() {
        val q = PhotoQuality.assess(boxBlur(image("dolo_soft.jpg"), 12))
        assertTrue(q.toString(), q.hopeless)
        assertEquals(PhotoQuality.Issue.BLURRY, q.suspect)
        assertTrue(q.advice().contains("steady"))
    }

    @Test
    fun aSlightBlurIsBlamedButStillRead() {
        val q = PhotoQuality.assess(boxBlur(image("dolo_upright.png"), 10))
        assertFalse(q.toString(), q.hopeless)
        assertEquals(PhotoQuality.Issue.BLURRY, q.suspect)
    }

    @Test
    fun aBlownOutPhotoIsGlare() {
        val q = PhotoQuality.assess(map(image("dolo_upright.png")) { x, _, rgb -> if (x < 800) 0xFFFFFF else rgb })
        assertTrue(q.toString(), q.glare > 0.3)
        assertEquals(PhotoQuality.Issue.GLARE, q.suspect)
        assertTrue(q.advice().contains("Glare"))
    }

    @Test
    fun aDarkPhotoIsDark() {
        val q = PhotoQuality.assess(map(image("dolo_upright.png")) { _, r, _ ->
            val v = r * 12 / 100
            (v shl 16) or (v shl 8) or v
        })
        assertTrue(q.toString(), q.hopeless)
        assertEquals(PhotoQuality.Issue.DARK, q.suspect)
    }

    @Test
    fun tinyImagesDoNotCrash() {
        val q = PhotoQuality.assess(RgbImage(2, 2, IntArray(4) { 0xFF808080.toInt() }))
        assertTrue(q.hopeless)
    }
}
