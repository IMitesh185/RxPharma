package com.rxpharma.ocr

/**
 * An H x W x 3 uint8 image, row-major and interleaved: numpy's layout for an RGB
 * picture, which is what every OpenCV/Pillow step replicated here works on.
 */
internal class Rgb(val width: Int, val height: Int, val px: ByteArray = ByteArray(width * height * 3)) {
    init {
        require(width > 0 && height > 0) { "empty image" }
        require(px.size == width * height * 3) { "pixel count does not match the size" }
    }

    /** Clockwise rotation by a multiple of 90 degrees; lossless, like PIL's transpose. */
    fun rotateClockwise(degrees: Int): Rgb {
        val w = width
        val h = height
        return when (((degrees % 360) + 360) % 360) {
            0 -> this
            90 -> {
                // dst(x', y') = src(y', h - 1 - x'), dst is h wide and w high
                val out = Rgb(h, w)
                val d = out.px
                var o = 0
                for (yd in 0 until w) {
                    for (xd in 0 until h) {
                        val s = ((h - 1 - xd) * w + yd) * 3
                        d[o] = px[s]; d[o + 1] = px[s + 1]; d[o + 2] = px[s + 2]
                        o += 3
                    }
                }
                out
            }
            180 -> {
                val out = Rgb(w, h)
                val d = out.px
                val n = w * h
                for (i in 0 until n) {
                    val s = (n - 1 - i) * 3
                    val o = i * 3
                    d[o] = px[s]; d[o + 1] = px[s + 1]; d[o + 2] = px[s + 2]
                }
                out
            }
            270 -> {
                // dst(x', y') = src(w - 1 - y', x')
                val out = Rgb(h, w)
                val d = out.px
                var o = 0
                for (yd in 0 until w) {
                    for (xd in 0 until h) {
                        val s = (xd * w + (w - 1 - yd)) * 3
                        d[o] = px[s]; d[o + 1] = px[s + 1]; d[o + 2] = px[s + 2]
                        o += 3
                    }
                }
                out
            }
            else -> throw IllegalArgumentException("rotation must be a multiple of 90 degrees: $degrees")
        }
    }

    companion object {
        /** The RGB channels of an ARGB image (alpha is ignored, as PIL's convert("RGB") does). */
        fun of(image: RgbImage): Rgb {
            val out = Rgb(image.width, image.height)
            val d = out.px
            val src = image.argb
            var o = 0
            for (p in src) {
                d[o] = (p shr 16).toByte()
                d[o + 1] = (p shr 8).toByte()
                d[o + 2] = p.toByte()
                o += 3
            }
            return out
        }
    }
}
