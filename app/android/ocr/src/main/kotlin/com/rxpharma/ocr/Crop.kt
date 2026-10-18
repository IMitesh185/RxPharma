package com.rxpharma.ocr

import kotlin.math.abs
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.sqrt

/**
 * rapidocr's `get_rotate_crop_image`: warp the quadrilateral to an upright rectangle
 * with `cv2.warpPerspective(..., INTER_CUBIC, BORDER_REPLICATE)` and turn it a quarter
 * counter-clockwise when it is at least 1.5x taller than wide.
 *
 * The warp reproduces OpenCV 5's table-free bicubic kernel as dispatched on the PC
 * (float coordinates from the float32 inverse matrix, A = -0.75 weights, fused
 * multiply-adds, round half to even).
 */
internal object CvCrop {
    private const val A = -0.75f

    fun rotateCrop(img: Rgb, box: FloatArray): Rgb {
        val w = max(norm(box, 0, 1), norm(box, 2, 3)).toInt()
        val h = max(norm(box, 0, 3), norm(box, 1, 2)).toInt()
        val dst = floatArrayOf(0f, 0f, w.toFloat(), 0f, w.toFloat(), h.toFloat(), 0f, h.toFloat())
        val m = perspectiveTransform(box, dst)
        val out = warpPerspectiveCubic(img, invert3x3(m), w, h)
        return if (h * 1.0 / w >= 1.5) out.rotateClockwise(270) else out
    }

    /** np.linalg.norm of the float32 difference of two points (correctly rounded float32). */
    fun norm(b: FloatArray, i: Int, j: Int): Float {
        val dx = b[2 * i] - b[2 * j]
        val dy = b[2 * i + 1] - b[2 * j + 1]
        val sq = dx * dx + dy * dy
        return sqrt(sq.toDouble()).toFloat()
    }

    /** cv::getPerspectiveTransform (c22 = 1, 8x8 LU solve). Returns the 3x3 matrix row-major. */
    fun perspectiveTransform(src: FloatArray, dst: FloatArray): DoubleArray {
        val a = Array(8) { DoubleArray(8) }
        val b = DoubleArray(8)
        for (i in 0 until 4) {
            val sx = src[2 * i]
            val sy = src[2 * i + 1]
            val dx = dst[2 * i]
            val dy = dst[2 * i + 1]
            a[i][0] = sx.toDouble(); a[i + 4][3] = sx.toDouble()
            a[i][1] = sy.toDouble(); a[i + 4][4] = sy.toDouble()
            a[i][2] = 1.0; a[i + 4][5] = 1.0
            a[i][6] = (-sx * dx).toDouble()
            a[i][7] = (-sy * dx).toDouble()
            a[i + 4][6] = (-sx * dy).toDouble()
            a[i + 4][7] = (-sy * dy).toDouble()
            b[i] = dx.toDouble()
            b[i + 4] = dy.toDouble()
        }
        val ok = luSolve(a, b)
        val m = DoubleArray(9)
        if (ok) {
            for (i in 0 until 8) m[i] = b[i]
            m[8] = 1.0
        } else {
            m[0] = 1.0; m[4] = 1.0; m[8] = 1.0
        }
        return m
    }

    /** OpenCV's LUImpl (partial pivoting), solving in place into [b]. */
    private fun luSolve(a: Array<DoubleArray>, b: DoubleArray): Boolean {
        val m = 8
        val eps = 2.220446049250313E-16 * 100
        for (i in 0 until m) {
            var k = i
            for (j in i + 1 until m) if (abs(a[j][i]) > abs(a[k][i])) k = j
            if (abs(a[k][i]) < eps) return false
            if (k != i) {
                val t = a[i]; a[i] = a[k]; a[k] = t
                val tb = b[i]; b[i] = b[k]; b[k] = tb
            }
            val d = -1 / a[i][i]
            for (j in i + 1 until m) {
                val alpha = a[j][i] * d
                for (c in i + 1 until m) a[j][c] += alpha * a[i][c]
                b[j] += alpha * b[i]
            }
        }
        for (i in m - 1 downTo 0) {
            var s = b[i]
            for (c in i + 1 until m) s -= a[i][c] * b[c]
            b[i] = s / a[i][i]
        }
        return true
    }

    /** cv::invert for a 3x3 double matrix (DECOMP_LU takes the explicit cofactor path). */
    fun invert3x3(s: DoubleArray): DoubleArray {
        fun e(r: Int, c: Int) = s[r * 3 + c]
        var d = e(0, 0) * (e(1, 1) * e(2, 2) - e(1, 2) * e(2, 1)) -
            e(0, 1) * (e(1, 0) * e(2, 2) - e(1, 2) * e(2, 0)) +
            e(0, 2) * (e(1, 0) * e(2, 1) - e(1, 1) * e(2, 0))
        if (d == 0.0) return DoubleArray(9)
        d = 1.0 / d
        return doubleArrayOf(
            (e(1, 1) * e(2, 2) - e(1, 2) * e(2, 1)) * d,
            (e(0, 2) * e(2, 1) - e(0, 1) * e(2, 2)) * d,
            (e(0, 1) * e(1, 2) - e(0, 2) * e(1, 1)) * d,
            (e(1, 2) * e(2, 0) - e(1, 0) * e(2, 2)) * d,
            (e(0, 0) * e(2, 2) - e(0, 2) * e(2, 0)) * d,
            (e(0, 2) * e(1, 0) - e(0, 0) * e(1, 2)) * d,
            (e(1, 0) * e(2, 1) - e(1, 1) * e(2, 0)) * d,
            (e(0, 1) * e(2, 0) - e(0, 0) * e(2, 1)) * d,
            (e(0, 0) * e(1, 1) - e(0, 1) * e(1, 0)) * d,
        )
    }

    /** a * b + c rounded once (OpenCV's v_fma on AVX2); the product is exact in double. */
    private fun fma(a: Float, b: Float, c: Float): Float = (a.toDouble() * b.toDouble() + c.toDouble()).toFloat()

    /** genericWarp(INTER_CUBIC, BORDER_REPLICATE) with an inverse map [inv] (dst -> src). */
    fun warpPerspectiveCubic(src: Rgb, inv: DoubleArray, dw: Int, dh: Int): Rgb {
        val out = Rgb(dw, dh)
        val d = out.px
        val s = src.px
        val sw = src.width
        val sh = src.height
        val m = FloatArray(9) { inv[it].toFloat() }
        val mXX = m[0].toDouble()
        val mYX = m[3].toDouble()
        val mZX = m[6].toDouble()
        val bigW = max(sw, 16)
        val bigH = max(sh, 16)
        val minX = (-bigW).toFloat()
        val maxX = (bigW * 2).toFloat()
        val minY = (-bigH).toFloat()
        val maxY = (bigH * 2).toFloat()
        val wx = FloatArray(4)
        val wy = FloatArray(4)
        val xi = IntArray(4)
        val acc = FloatArray(3)
        var o = 0
        for (y in 0 until dh) {
            val yf = y.toFloat()
            val mx = (yf * m[1] + m[2]).toDouble()
            val my = (yf * m[4] + m[5]).toDouble()
            val mz = (yf * m[7] + m[8]).toDouble()
            for (x in 0 until dw) {
                val xf = x.toDouble()
                val invz = 1.0 / (mz + mZX * xf)
                val sx = ((mx + mXX * xf) * invz).toFloat()
                val sy = ((my + mYX * xf) * invz).toFloat()
                val vx = sx.coerceIn(minX, maxX)
                val vy = sy.coerceIn(minY, maxY)
                val ix = floor(vx).toInt()
                val iy = floor(vy).toInt()
                weights(vx - ix.toFloat(), wx)
                weights(vy - iy.toFloat(), wy)
                for (k in 0 until 4) xi[k] = (ix - 1 + k).coerceIn(0, sw - 1) * 3
                acc[0] = 0f; acc[1] = 0f; acc[2] = 0f
                for (r in 0 until 4) {
                    val row = (iy - 1 + r).coerceIn(0, sh - 1) * sw * 3
                    for (c in 0 until 3) {
                        val v0 = (s[row + xi[0] + c].toInt() and 0xFF).toFloat()
                        val v1 = (s[row + xi[1] + c].toInt() and 0xFF).toFloat()
                        val v2 = (s[row + xi[2] + c].toInt() and 0xFF).toFloat()
                        val v3 = (s[row + xi[3] + c].toInt() and 0xFF).toFloat()
                        var sum = fma(v1, wx[1], v0 * wx[0])
                        sum = fma(v2, wx[2], sum)
                        sum = fma(v3, wx[3], sum)
                        acc[c] = fma(sum, wy[r], acc[c])
                    }
                }
                for (c in 0 until 3) d[o++] = Math.rint(acc[c].toDouble()).toInt().coerceIn(0, 255).toByte()
            }
        }
        return out
    }

    private fun weights(alpha: Float, w: FloatArray) {
        val a2 = alpha * alpha
        val b = 1f - alpha
        val b2 = b * b
        val w0 = A * (alpha * b2)
        val w3 = A * (a2 * b)
        val w1 = fma(a2, fma(A + 2f, alpha, -(A + 3f)), 1f)
        w[0] = w0
        w[1] = w1
        w[2] = 1f - w0 - w1 - w3
        w[3] = w3
    }
}
