package com.rxpharma.ocr

import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min

/**
 * `cv2.resize(img, (w, h))` for 8-bit 3-channel images (default INTER_LINEAR), bit-exact
 * with OpenCV's generic fixed-point path: 11-bit coefficients, the `(x >> 4) * b >> 16`
 * vertical step, and the 2x2 box average OpenCV switches to for an exact halving.
 */
internal object CvResize {
    private const val COEF_SCALE = 2048 // INTER_RESIZE_COEF_SCALE
    private const val DBL_EPSILON = 2.220446049250313E-16

    fun linear(src: Rgb, dw: Int, dh: Int): Rgb {
        require(dw > 0 && dh > 0)
        val sw = src.width
        val sh = src.height
        if (dw == sw && dh == sh) return Rgb(sw, sh, src.px.copyOf())

        val invX = dw.toDouble() / sw
        val invY = dh.toDouble() / sh
        val scaleX = 1.0 / invX
        val scaleY = 1.0 / invY
        val iscaleX = Math.rint(scaleX).toInt()
        val iscaleY = Math.rint(scaleY).toInt()
        val areaFast = abs(scaleX - iscaleX) < DBL_EPSILON && abs(scaleY - iscaleY) < DBL_EPSILON
        if (areaFast && iscaleX == 2 && iscaleY == 2) return halve(src, dw, dh)

        val xofs = IntArray(dw)
        val ax0 = IntArray(dw)
        val ax1 = IntArray(dw)
        var xmax = dw
        for (dx in 0 until dw) {
            var fx = ((dx + 0.5) * scaleX - 0.5).toFloat()
            var sx = floor(fx).toInt()
            fx -= sx.toFloat()
            if (sx < 0) {
                fx = 0f; sx = 0
            }
            if (sx + 1 >= sw) {
                xmax = min(xmax, dx)
                if (sx >= sw - 1) {
                    fx = 0f; sx = sw - 1
                }
            }
            xofs[dx] = sx * 3
            ax0[dx] = roundShort((1f - fx) * COEF_SCALE)
            ax1[dx] = roundShort(fx * COEF_SCALE)
        }
        val yofs = IntArray(dh)
        val by0 = IntArray(dh)
        val by1 = IntArray(dh)
        for (dy in 0 until dh) {
            var fy = ((dy + 0.5) * scaleY - 0.5).toFloat()
            val sy = floor(fy).toInt()
            fy -= sy.toFloat()
            yofs[dy] = sy
            by0[dy] = roundShort((1f - fy) * COEF_SCALE)
            by1[dy] = roundShort(fy * COEF_SCALE)
        }

        val rowLen = dw * 3
        val out = Rgb(dw, dh)
        val d = out.px
        var rowA = IntArray(rowLen)
        var rowB = IntArray(rowLen)
        var rowAY = -1
        var rowBY = -1
        for (dy in 0 until dh) {
            val y0 = clipRow(yofs[dy], sh)
            val y1 = clipRow(yofs[dy] + 1, sh)
            // keep the horizontally resized rows of y0 / y1 (rows are monotonic in dy)
            if (rowAY != y0) {
                if (rowBY == y0) {
                    val t = rowA; rowA = rowB; rowB = t; rowBY = rowAY; rowAY = y0
                } else {
                    horizontal(src.px, y0 * sw * 3, rowA, dw, xmax, xofs, ax0, ax1); rowAY = y0
                }
            }
            val s1: IntArray
            if (y1 == y0) {
                s1 = rowA
            } else {
                if (rowBY != y1) {
                    horizontal(src.px, y1 * sw * 3, rowB, dw, xmax, xofs, ax0, ax1); rowBY = y1
                }
                s1 = rowB
            }
            val b0 = by0[dy]
            val b1 = by1[dy]
            var o = dy * rowLen
            for (x in 0 until rowLen) {
                d[o++] = ((((b0 * (rowA[x] shr 4)) shr 16) + ((b1 * (s1[x] shr 4)) shr 16) + 2) shr 2).toByte()
            }
        }
        return out
    }

    private fun horizontal(s: ByteArray, base: Int, row: IntArray, dw: Int, xmax: Int, xofs: IntArray, a0: IntArray, a1: IntArray) {
        var o = 0
        for (dx in 0 until dw) {
            val sx = base + xofs[dx]
            if (dx < xmax) {
                val c0 = a0[dx]
                val c1 = a1[dx]
                row[o] = (s[sx].toInt() and 0xFF) * c0 + (s[sx + 3].toInt() and 0xFF) * c1
                row[o + 1] = (s[sx + 1].toInt() and 0xFF) * c0 + (s[sx + 4].toInt() and 0xFF) * c1
                row[o + 2] = (s[sx + 2].toInt() and 0xFF) * c0 + (s[sx + 5].toInt() and 0xFF) * c1
            } else {
                row[o] = (s[sx].toInt() and 0xFF) * COEF_SCALE
                row[o + 1] = (s[sx + 1].toInt() and 0xFF) * COEF_SCALE
                row[o + 2] = (s[sx + 2].toInt() and 0xFF) * COEF_SCALE
            }
            o += 3
        }
    }

    /** OpenCV's resizeAreaFast for an exact 2x reduction: (a + b + c + d + 2) >> 2. */
    private fun halve(src: Rgb, dw: Int, dh: Int): Rgb {
        val out = Rgb(dw, dh)
        val s = src.px
        val d = out.px
        val stride = src.width * 3
        var o = 0
        for (dy in 0 until dh) {
            val r0 = 2 * dy * stride
            val r1 = r0 + stride
            for (dx in 0 until dw) {
                val i = dx * 6
                for (c in 0 until 3) {
                    val sum = (s[r0 + i + c].toInt() and 0xFF) + (s[r0 + i + 3 + c].toInt() and 0xFF) +
                        (s[r1 + i + c].toInt() and 0xFF) + (s[r1 + i + 3 + c].toInt() and 0xFF)
                    d[o++] = ((sum + 2) shr 2).toByte()
                }
            }
        }
        return out
    }

    /** OpenCV's clip(x, a, b): x >= a ? (x < b ? x : b - 1) : a */
    private fun clipRow(y: Int, h: Int): Int = if (y >= 0) (if (y < h) y else h - 1) else 0

    /** saturate_cast<short>(float): round half to even, then clamp. */
    private fun roundShort(v: Float): Int = Math.rint(v.toDouble()).toInt().coerceIn(-32768, 32767)
}

/**
 * Pillow's `Image.resize(size)` for RGB, whose default filter is BICUBIC (a = -0.5,
 * support scaled by the reduction, i.e. antialiased), bit-exact with Pillow's 8-bit
 * fixed-point implementation (22 fractional bits). This is how the PC caps a photo.
 */
internal object PilResize {
    private const val PRECISION_BITS = 32 - 8 - 2
    private const val SUPPORT = 2.0

    private class Coeffs(val ksize: Int, val bounds: IntArray, val kk: IntArray)

    fun bicubic(image: RgbImage, dw: Int, dh: Int): Rgb {
        val sw = image.width
        val sh = image.height
        require(dw > 0 && dh > 0)
        val needH = dw != sw
        val needV = dh != sh
        val cx = coeffs(sw, dw)
        val cy = coeffs(sh, dh)
        val argb = image.argb

        if (!needH && !needV) return Rgb.of(image)

        // rows of the source the vertical pass reads
        val yFirst = cy.bounds[0]
        val yLast = cy.bounds[dh * 2 - 2] + cy.bounds[dh * 2 - 1]

        if (!needH) {
            return vertical(sw, dh, cy) { y, x, c -> (argb[y * sw + x] shr (16 - 8 * c)) and 0xFF }
        }

        val tempH = if (needV) yLast - yFirst else sh
        val y0 = if (needV) yFirst else 0
        val temp = ByteArray(dw * tempH * 3)
        val half = 1 shl (PRECISION_BITS - 1)
        val ks = cx.ksize
        for (yy in 0 until tempH) {
            val row = (yy + y0) * sw
            var o = yy * dw * 3
            for (xx in 0 until dw) {
                val xmin = cx.bounds[xx * 2]
                val xn = cx.bounds[xx * 2 + 1]
                val k = xx * ks
                var s0 = half
                var s1 = half
                var s2 = half
                for (x in 0 until xn) {
                    val p = argb[row + x + xmin]
                    val w = cx.kk[k + x]
                    s0 += ((p shr 16) and 0xFF) * w
                    s1 += ((p shr 8) and 0xFF) * w
                    s2 += (p and 0xFF) * w
                }
                temp[o] = clip8(s0).toByte(); temp[o + 1] = clip8(s1).toByte(); temp[o + 2] = clip8(s2).toByte()
                o += 3
            }
        }
        if (!needV) return Rgb(dw, dh, temp)
        val shifted = IntArray(cy.bounds.size) { i -> if (i % 2 == 0) cy.bounds[i] - yFirst else cy.bounds[i] }
        val cyShifted = Coeffs(cy.ksize, shifted, cy.kk)
        return vertical(dw, dh, cyShifted) { y, x, c -> temp[(y * dw + x) * 3 + c].toInt() and 0xFF }
    }

    private inline fun vertical(w: Int, dh: Int, cy: Coeffs, src: (Int, Int, Int) -> Int): Rgb {
        val out = Rgb(w, dh)
        val d = out.px
        val half = 1 shl (PRECISION_BITS - 1)
        val ks = cy.ksize
        var o = 0
        for (yy in 0 until dh) {
            val ymin = cy.bounds[yy * 2]
            val yn = cy.bounds[yy * 2 + 1]
            val k = yy * ks
            for (xx in 0 until w) {
                var s0 = half
                var s1 = half
                var s2 = half
                for (y in 0 until yn) {
                    val wgt = cy.kk[k + y]
                    s0 += src(y + ymin, xx, 0) * wgt
                    s1 += src(y + ymin, xx, 1) * wgt
                    s2 += src(y + ymin, xx, 2) * wgt
                }
                d[o] = clip8(s0).toByte(); d[o + 1] = clip8(s1).toByte(); d[o + 2] = clip8(s2).toByte()
                o += 3
            }
        }
        return out
    }

    private fun clip8(v: Int): Int = when {
        v >= (1 shl PRECISION_BITS shl 8) -> 255
        v <= 0 -> 0
        else -> v shr PRECISION_BITS
    }

    private fun filter(x0: Double): Double {
        val x = if (x0 < 0.0) -x0 else x0
        if (x < 1.0) return ((-0.5 + 2.0) * x - (-0.5 + 3.0)) * x * x + 1
        if (x < 2.0) return (((x - 5) * x + 8) * x - 4) * -0.5
        return 0.0
    }

    /** Resample.c precompute_coeffs + normalize_coeffs_8bpc for box [0, inSize). */
    private fun coeffs(inSize: Int, outSize: Int): Coeffs {
        val scale = inSize.toFloat().toDouble() / outSize
        val filterscale = max(scale, 1.0)
        val support = SUPPORT * filterscale
        val ksize = ceil(support).toInt() * 2 + 1
        val bounds = IntArray(outSize * 2)
        val kk = IntArray(outSize * ksize)
        val pre = DoubleArray(ksize)
        for (xx in 0 until outSize) {
            val center = (xx + 0.5) * scale
            var ww = 0.0
            val ss = 1.0 / filterscale
            var xmin = (center - support + 0.5).toInt()
            if (xmin < 0) xmin = 0
            var xmax = (center + support + 0.5).toInt()
            if (xmax > inSize) xmax = inSize
            xmax -= xmin
            for (x in 0 until xmax) {
                val w = filter(((x + xmin) - center + 0.5) * ss)
                pre[x] = w
                ww += w
            }
            for (x in 0 until xmax) {
                if (ww != 0.0) pre[x] /= ww
            }
            for (x in 0 until ksize) {
                val v = if (x < xmax) pre[x] else 0.0
                kk[xx * ksize + x] = if (v < 0) (-0.5 + v * (1 shl PRECISION_BITS)).toInt()
                else (0.5 + v * (1 shl PRECISION_BITS)).toInt()
            }
            bounds[xx * 2] = xmin
            bounds[xx * 2 + 1] = xmax
        }
        return Coeffs(ksize, bounds, kk)
    }
}
