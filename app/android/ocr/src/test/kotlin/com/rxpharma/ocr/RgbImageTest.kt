package com.rxpharma.ocr

import org.junit.Assert.assertEquals
import org.junit.Test

class RgbImageTest {
    @Test
    fun keepsItsSize() {
        val image = RgbImage(2, 1, intArrayOf(0xFFFFFFFF.toInt(), 0xFF000000.toInt()))
        assertEquals(2, image.width)
        assertEquals(1, image.height)
    }
}
