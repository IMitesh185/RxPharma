package com.rxpharma.ocr

import kotlin.math.max

/**
 * How good one still of a burst is, from its luminance (0-255, row-major): [sharpness] is the
 * variance of the Laplacian (high when letters have crisp edges), [glare] the share of
 * saturated pixels (specular reflections off foil or a lit sheet). Both are measured on a copy
 * shrunk to about [SIDE] pixels, so a 12 MP photo costs a few milliseconds and scores are
 * comparable with [PhotoQuality].
 */
class ShotScore(val sharpness: Double, val glare: Double) {
    override fun toString() = "sharpness %.1f, glare %.1f%%".format(sharpness, glare * 100)

    /** Where the best shot of a burst is, and whether every shot had glare. */
    class Pick(val index: Int, val allGlared: Boolean)

    companion object {
        const val SIDE = 640
        const val GLARE_LEVEL = 250
        const val GLARE_LIMIT = 0.12

        /** Luminance of ARGB pixels, the way [PhotoQuality] weighs the channels. */
        fun luminance(argb: IntArray): IntArray = IntArray(argb.size) {
            val p = argb[it]
            (299 * ((p shr 16) and 0xFF) + 587 * ((p shr 8) and 0xFF) + 114 * (p and 0xFF)) / 1000
        }

        fun assess(lum: IntArray, width: Int, height: Int): ShotScore {
            require(lum.size >= width * height) { "luminance array is smaller than ${width}x$height" }
            if (width < 1 || height < 1) return ShotScore(0.0, 0.0)
            val step = max(1, (max(width, height) + SIDE - 1) / SIDE)
            val w = max(1, width / step)
            val h = max(1, height / step)
            val small = IntArray(w * h)
            for (y in 0 until h) for (x in 0 until w) {
                var acc = 0
                var n = 0
                for (dy in 0 until step) {
                    val sy = y * step + dy
                    if (sy >= height) break
                    for (dx in 0 until step) {
                        val sx = x * step + dx
                        if (sx >= width) break
                        acc += lum[sy * width + sx]
                        n++
                    }
                }
                small[y * w + x] = if (n == 0) 0 else acc / n
            }
            return ShotScore(laplacianVariance(small, w, h), glareRatio(small, w, h))
        }

        fun laplacianVariance(g: IntArray, w: Int, h: Int): Double {
            if (w < 3 || h < 3) return 0.0
            var sum = 0.0
            var sumSq = 0.0
            var n = 0
            for (y in 1 until h - 1) {
                for (x in 1 until w - 1) {
                    val i = y * w + x
                    val l = (g[i - 1] + g[i + 1] + g[i - w] + g[i + w] - 4 * g[i]).toDouble()
                    sum += l
                    sumSq += l * l
                    n++
                }
            }
            val mean = sum / n
            return sumSq / n - mean * mean
        }

        /** Share of pixels at or above [level]. */
        fun glareRatio(lum: IntArray, w: Int, h: Int, level: Int = GLARE_LEVEL): Double {
            val n = w * h
            if (n <= 0) return 0.0
            var hot = 0
            for (i in 0 until n) if (lum[i] >= level) hot++
            return hot.toDouble() / n
        }

        /**
         * The sharpest shot whose glare is under [glareLimit]; when every shot is glared, the
         * sharpest of all, flagged. Ties go to the earlier shot. Null for an empty burst.
         */
        fun pick(scores: List<ShotScore>, glareLimit: Double = GLARE_LIMIT): Pick? {
            if (scores.isEmpty()) return null
            val clean = scores.indices.filter { scores[it].glare < glareLimit }
            val pool = clean.ifEmpty { scores.indices.toList() }
            var best = pool.first()
            for (i in pool) if (scores[i].sharpness > scores[best].sharpness) best = i
            return Pick(best, clean.isEmpty())
        }
    }
}
