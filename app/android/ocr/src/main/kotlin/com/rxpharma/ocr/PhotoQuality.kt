package com.rxpharma.ocr

import kotlin.math.max

/**
 * A quick look at a photo before the (slower) reader runs: is it sharp enough, lit well
 * enough, and free of blown-out glare? It works on a copy shrunk to [SIDE] pixels, so it
 * takes a few milliseconds even for a 12 MP photo.
 *
 * The limits come from the stored test strips (sharp scans measure 1,600-2,100, a soft
 * but readable photo 180, a 9 px blur 14) and are meant to be tuned on the shop phone.
 */
class PhotoQuality private constructor(
    /** Variance of the Laplacian: high when letters have crisp edges. */
    val sharpness: Double,
    /** Share of pixels that are completely white. */
    val glare: Double,
    /** Average brightness, 0-255. */
    val brightness: Double,
) {
    enum class Issue { BLURRY, GLARE, DARK }

    /** The problem to blame if this photo cannot be read, or null if nothing stands out. */
    val suspect: Issue?
        get() = when {
            brightness < DARK_SUSPECT -> Issue.DARK
            glare >= GLARE_SUSPECT -> Issue.GLARE
            sharpness < SOFT -> Issue.BLURRY
            else -> null
        }

    /** True when reading would only waste time: the photo is hopeless and should be retaken. */
    val hopeless: Boolean
        get() = brightness < DARK_HOPELESS || glare >= GLARE_HOPELESS || sharpness < BLURRY_HOPELESS

    fun advice(): String = when {
        brightness < DARK_SUSPECT -> "Too dark. Turn the light on, or move to a brighter place."
        glare >= GLARE_SUSPECT -> "Glare on the foil. Tilt the strip a little, or turn the light off."
        sharpness < SOFT -> "Blurred. Hold the phone steady, tap the strip to focus, and keep it 10-15 cm away."
        else -> "Hold the strip flat, 10-15 cm away, with the printing filling the picture."
    }

    override fun toString() = "sharpness %.1f, glare %.1f%%, brightness %.0f".format(sharpness, glare * 100, brightness)

    companion object {
        const val SIDE = 640
        const val BLURRY_HOPELESS = 10.0
        const val SOFT = 60.0
        const val GLARE_SUSPECT = 0.12
        const val GLARE_HOPELESS = 0.35
        const val DARK_SUSPECT = 70.0
        const val DARK_HOPELESS = 35.0

        fun assess(image: RgbImage): PhotoQuality {
            val longest = max(image.width, image.height)
            val step = max(1, (longest + SIDE - 1) / SIDE)
            val w = max(1, image.width / step)
            val h = max(1, image.height / step)
            val gray = IntArray(w * h)
            var sum = 0.0
            var white = 0
            for (y in 0 until h) {
                for (x in 0 until w) {
                    // average the step x step block so thin letters are not lost to sampling
                    var acc = 0
                    var n = 0
                    var allWhite = true
                    for (dy in 0 until step) {
                        val sy = y * step + dy
                        if (sy >= image.height) break
                        for (dx in 0 until step) {
                            val sx = x * step + dx
                            if (sx >= image.width) break
                            val p = image.argb[sy * image.width + sx]
                            val r = (p shr 16) and 0xFF
                            val g = (p shr 8) and 0xFF
                            val b = p and 0xFF
                            acc += (299 * r + 587 * g + 114 * b) / 1000
                            if (r < 250 || g < 250 || b < 250) allWhite = false
                            n++
                        }
                    }
                    val v = if (n == 0) 0 else acc / n
                    gray[y * w + x] = v
                    sum += v
                    if (allWhite && n > 0) white++
                }
            }
            return PhotoQuality(ShotScore.laplacianVariance(gray, w, h), white.toDouble() / (w * h), sum / (w * h))
        }
    }
}
