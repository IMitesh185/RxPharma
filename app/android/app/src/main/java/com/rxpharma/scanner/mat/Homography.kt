package com.rxpharma.scanner.mat

import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.sqrt

data class Pt(val x: Double, val y: Double) {
    operator fun plus(o: Pt) = Pt(x + o.x, y + o.y)
    operator fun minus(o: Pt) = Pt(x - o.x, y - o.y)
    operator fun times(k: Double) = Pt(x * k, y * k)
    fun dist(o: Pt): Double = hypot(x - o.x, y - o.y)
}

/** A 3x3 projective transform, row-major [h00 h01 h02; h10 h11 h12; h20 h21 h22]. */
class Homography(val m: DoubleArray) {
    fun apply(x: Double, y: Double): Pt {
        val w = m[6] * x + m[7] * y + m[8]
        return Pt((m[0] * x + m[1] * y + m[2]) / w, (m[3] * x + m[4] * y + m[5]) / w)
    }

    fun apply(p: Pt): Pt = apply(p.x, p.y)

    fun inverse(): Homography? {
        val a = m
        val c00 = a[4] * a[8] - a[5] * a[7]
        val c01 = a[5] * a[6] - a[3] * a[8]
        val c02 = a[3] * a[7] - a[4] * a[6]
        val det = a[0] * c00 + a[1] * c01 + a[2] * c02
        if (abs(det) < 1e-12) return null
        val inv = doubleArrayOf(
            c00, a[2] * a[7] - a[1] * a[8], a[1] * a[5] - a[2] * a[4],
            c01, a[0] * a[8] - a[2] * a[6], a[2] * a[3] - a[0] * a[5],
            c02, a[1] * a[6] - a[0] * a[7], a[0] * a[4] - a[1] * a[3],
        )
        return Homography(DoubleArray(9) { inv[it] / det })
    }

    operator fun times(o: Homography): Homography {
        val r = DoubleArray(9)
        for (i in 0 until 3) for (j in 0 until 3) for (k in 0 until 3) r[i * 3 + j] += m[i * 3 + k] * o.m[k * 3 + j]
        return Homography(r)
    }

    companion object {
        /** Maps the unit square (0,0),(1,0),(1,1),(0,1) onto the quad [q] (given in that order). */
        fun squareToQuad(q: List<Pt>): Homography? {
            val (p0, p1, p2, p3) = q
            val dx1 = p1.x - p2.x
            val dx2 = p3.x - p2.x
            val dx3 = p0.x - p1.x + p2.x - p3.x
            val dy1 = p1.y - p2.y
            val dy2 = p3.y - p2.y
            val dy3 = p0.y - p1.y + p2.y - p3.y
            val g: Double
            val h: Double
            if (abs(dx3) < 1e-12 && abs(dy3) < 1e-12) {
                g = 0.0
                h = 0.0
            } else {
                val den = dx1 * dy2 - dy1 * dx2
                if (abs(den) < 1e-12) return null
                g = (dx3 * dy2 - dy3 * dx2) / den
                h = (dx1 * dy3 - dy1 * dx3) / den
            }
            return Homography(doubleArrayOf(
                p1.x - p0.x + g * p1.x, p3.x - p0.x + h * p3.x, p0.x,
                p1.y - p0.y + g * p1.y, p3.y - p0.y + h * p3.y, p0.y,
                g, h, 1.0,
            ))
        }

        /**
         * The transform taking each [src] point to its [dst] point, least squares over all of them
         * (at least 4, not all on one line). Both sets are normalised first so millimetres and
         * pixels can be mixed. Null when the points do not determine one.
         */
        fun fit(src: List<Pt>, dst: List<Pt>): Homography? {
            if (src.size != dst.size || src.size < 4) return null
            val ts = normaliser(src)
            val td = normaliser(dst)
            val s = src.map { ts.apply(it) }
            val d = dst.map { td.apply(it) }
            val ata = Array(8) { DoubleArray(8) }
            val atb = DoubleArray(8)
            fun add(row: DoubleArray, b: Double) {
                for (i in 0 until 8) {
                    atb[i] += row[i] * b
                    for (j in 0 until 8) ata[i][j] += row[i] * row[j]
                }
            }
            for (i in s.indices) {
                val (x, y) = s[i]
                val (u, v) = d[i]
                add(doubleArrayOf(x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y), u)
                add(doubleArrayOf(0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y), v)
            }
            val sol = solve(ata, atb) ?: return null
            val hn = Homography(doubleArrayOf(sol[0], sol[1], sol[2], sol[3], sol[4], sol[5], sol[6], sol[7], 1.0))
            val tdInv = td.inverse() ?: return null
            return tdInv * hn * ts
        }

        private fun normaliser(pts: List<Pt>): Homography {
            val cx = pts.sumOf { it.x } / pts.size
            val cy = pts.sumOf { it.y } / pts.size
            val rms = sqrt(pts.sumOf { (it.x - cx) * (it.x - cx) + (it.y - cy) * (it.y - cy) } / pts.size)
            val k = if (rms < 1e-12) 1.0 else sqrt(2.0) / rms
            return Homography(doubleArrayOf(k, 0.0, -k * cx, 0.0, k, -k * cy, 0.0, 0.0, 1.0))
        }

        private fun solve(a: Array<DoubleArray>, b: DoubleArray): DoubleArray? {
            val n = b.size
            val m = Array(n) { i -> DoubleArray(n + 1) { j -> if (j < n) a[i][j] else b[i] } }
            for (col in 0 until n) {
                var piv = col
                for (r in col + 1 until n) if (abs(m[r][col]) > abs(m[piv][col])) piv = r
                if (abs(m[piv][col]) < 1e-10) return null
                val t = m[col]; m[col] = m[piv]; m[piv] = t
                for (r in 0 until n) {
                    if (r == col) continue
                    val f = m[r][col] / m[col][col]
                    for (c in col..n) m[r][c] -= f * m[col][c]
                }
            }
            return DoubleArray(n) { m[it][n] / m[it][it] }
        }
    }
}
