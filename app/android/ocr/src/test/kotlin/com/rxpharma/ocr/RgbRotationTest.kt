package com.rxpharma.ocr

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class RgbRotationTest {
    // 3 wide x 2 high; pixel value encodes its position: (y * 3 + x)
    private fun sample(): Rgb {
        val img = Rgb(3, 2)
        for (i in 0 until 6) {
            img.px[3 * i] = i.toByte(); img.px[3 * i + 1] = i.toByte(); img.px[3 * i + 2] = i.toByte()
        }
        return img
    }

    private fun Rgb.values() = IntArray(width * height) { px[3 * it].toInt() }

    @Test
    fun ninetyDegreesClockwise() {
        val r = sample().rotateClockwise(90)
        assertEquals(2, r.width); assertEquals(3, r.height)
        assertArrayEquals(intArrayOf(3, 0, 4, 1, 5, 2), r.values())
    }

    @Test
    fun oneEightyDegrees() {
        assertArrayEquals(intArrayOf(5, 4, 3, 2, 1, 0), sample().rotateClockwise(180).values())
    }

    @Test
    fun twoSeventyDegreesClockwise() {
        val r = sample().rotateClockwise(270)
        assertEquals(2, r.width); assertEquals(3, r.height)
        assertArrayEquals(intArrayOf(2, 5, 1, 4, 0, 3), r.values())
    }

    @Test
    fun fourQuarterTurnsAreTheIdentity() {
        var r = sample()
        repeat(4) { r = r.rotateClockwise(90) }
        assertArrayEquals(sample().values(), r.values())
    }

    @Test
    fun negativeAnglesWrapAndOddAnglesAreRefused() {
        assertArrayEquals(sample().rotateClockwise(270).values(), sample().rotateClockwise(-90).values())
        assertThrows(IllegalArgumentException::class.java) { sample().rotateClockwise(45) }
    }

    @Test
    fun anUprightBoxCropsToItsOwnSize() {
        val img = Rgb(40, 20)
        val box = floatArrayOf(5f, 4f, 25f, 4f, 25f, 14f, 5f, 14f)
        val crop = CvCrop.rotateCrop(img, box)
        assertEquals(20, crop.width)
        assertEquals(10, crop.height)
    }
}
