package com.rxpharma.ocr

/** An image as 0xAARRGGBB pixels, row by row. Plain data so the reader runs the
 *  same on a phone (from a Bitmap) and on a PC in tests (from a BufferedImage). */
class RgbImage(val width: Int, val height: Int, val argb: IntArray) {
    init {
        require(width > 0 && height > 0) { "empty image" }
        require(argb.size == width * height) { "pixel count does not match the size" }
    }
}
