package com.rxpharma.ocr

import kotlin.math.sqrt

/** cv::RotatedRect: centre, size and angle in degrees, all float32 as OpenCV stores them. */
internal class RotRect(val cx: Float, val cy: Float, val width: Float, val height: Float, val angle: Float)

/**
 * OpenCV 5's `convexHull` (integer points, counter-clockwise, return points), `minAreaRect`
 * (rotating calipers in float32) and `boxPoints`, ported operation for operation so the
 * float rounding — and therefore which pixel a corner truncates to — is the PC's.
 */
internal object CvGeometry {

    /** Indices of the hull vertices of the points (x[i], y[i]), i < n, in OpenCV's output order. */
    fun convexHull(xs: IntArray, ys: IntArray, n: Int): IntArray {
        if (n == 0) return IntArray(0)
        // std::sort by (x, y, original position)
        val off = 1 shl 20
        val keys = LongArray(n) { i ->
            ((xs[i] + off).toLong() shl 42) or ((ys[i] + off).toLong() shl 21) or i.toLong()
        }
        keys.sort()
        val ptr = IntArray(n) { (keys[it] and 0x1FFFFF).toInt() }
        var minyInd = 0
        var maxyInd = 0
        for (i in 1 until n) {
            val y = ys[ptr[i]]
            if (ys[ptr[minyInd]] > y) minyInd = i
            if (ys[ptr[maxyInd]] < y) maxyInd = i
        }
        val stack = IntArray(n + 4)
        val hull = IntArray(n)
        var nout = 0
        if (xs[ptr[0]] == xs[ptr[n - 1]] && ys[ptr[0]] == ys[ptr[n - 1]]) {
            hull[nout++] = 0
        } else {
            // upper half
            val tlCount0 = sklansky(ptr, xs, ys, 0, maxyInd, stack, 0, -1, 1)
            val trCount0 = sklansky(ptr, xs, ys, n - 1, maxyInd, stack, tlCount0, -1, -1)
            // counter-clockwise output: the two upper chains swap roles
            val tlOff = tlCount0
            val tlCount = trCount0
            val trOff = 0
            val trCount = tlCount0
            for (i in 0 until tlCount - 1) hull[nout++] = stack[tlOff + i]
            for (i in trCount - 1 downTo 1) hull[nout++] = stack[trOff + i]
            val stopIdx = if (trCount > 2) stack[trOff + 1] else if (tlCount > 2) stack[tlOff + tlCount - 2] else -1

            // lower half
            var blCount = sklansky(ptr, xs, ys, 0, minyInd, stack, 0, 1, -1)
            val brOff = blCount
            var brCount = sklansky(ptr, xs, ys, n - 1, minyInd, stack, brOff, 1, 1)
            if (stopIdx >= 0) {
                val checkIdx = if (blCount > 2) stack[1]
                else if (blCount + brCount > 2) stack[brOff + 2 - blCount] else -1
                if (checkIdx == stopIdx || (checkIdx >= 0 &&
                        xs[ptr[checkIdx]] == xs[ptr[stopIdx]] && ys[ptr[checkIdx]] == ys[ptr[stopIdx]])
                ) {
                    blCount = minOf(blCount, 2)
                    brCount = minOf(brCount, 2)
                }
            }
            for (i in 0 until blCount - 1) hull[nout++] = stack[i]
            for (i in brCount - 1 downTo 1) hull[nout++] = stack[brOff + i]
        }
        for (i in 0 until nout) hull[i] = ptr[hull[i]]

        // OpenCV shifts the hull cyclically so the original indices run monotonically
        if (nout >= 3) {
            var minIdx = 0
            var maxIdx = 0
            var lt = 0
            for (i in 1 until nout) {
                val idx = hull[i]
                if (hull[i - 1] < idx) lt++
                if (lt > 1 && lt <= i - 2) break
                if (idx < hull[minIdx]) minIdx = i
                if (idx > hull[maxIdx]) maxIdx = i
            }
            val mmdist = kotlin.math.abs(maxIdx - minIdx)
            if ((mmdist == 1 || mmdist == nout - 1) && (lt <= 1 || lt >= nout - 2)) {
                val ascending = (maxIdx + 1) % nout == minIdx
                val i0 = if (ascending) minIdx else maxIdx
                var j = i0
                if (i0 > 0) {
                    val tmp = IntArray(nout)
                    var i = 0
                    while (i < nout) {
                        val cur = hull[j]
                        tmp[i] = cur
                        val nextJ = if (j + 1 < nout) j + 1 else 0
                        val next = hull[nextJ]
                        if (i < nout - 1 && (ascending != (cur < next))) break
                        j = nextJ
                        i++
                    }
                    if (i == nout) System.arraycopy(tmp, 0, hull, 0, nout)
                }
            }
        }
        return hull.copyOf(nout)
    }

    private fun sign(v: Long): Int = if (v > 0) 1 else if (v < 0) -1 else 0

    private fun sklansky(
        ptr: IntArray, xs: IntArray, ys: IntArray, start: Int, end0: Int,
        stack: IntArray, so: Int, nsign: Int, sign2: Int,
    ): Int {
        var end = end0
        val incr = if (end > start) 1 else -1
        var pprev = start
        var pcur = pprev + incr
        var pnext = pcur + incr
        var stacksize = 3
        if (start == end || (xs[ptr[start]] == xs[ptr[end]] && ys[ptr[start]] == ys[ptr[end]])) {
            stack[so] = start
            return 1
        }
        stack[so] = pprev
        stack[so + 1] = pcur
        stack[so + 2] = pnext
        end += incr
        while (pnext != end) {
            val cury = ys[ptr[pcur]]
            val nexty = ys[ptr[pnext]]
            val by = nexty - cury
            if (sign(by.toLong()) != nsign) {
                val ax = xs[ptr[pcur]] - xs[ptr[pprev]]
                val ay = cury - ys[ptr[pprev]]
                val bx = xs[ptr[pnext]] - xs[ptr[pcur]]
                val convexity = ay.toLong() * bx - ax.toLong() * by
                if (sign(convexity) == sign2 && (ax != 0 || ay != 0)) {
                    pprev = pcur
                    pcur = pnext
                    pnext += incr
                    stack[so + stacksize] = pnext
                    stacksize++
                } else if (pprev == start) {
                    pcur = pnext
                    stack[so + 1] = pcur
                    pnext += incr
                    stack[so + 2] = pnext
                } else {
                    stack[so + stacksize - 2] = pnext
                    pcur = pprev
                    pprev = stack[so + stacksize - 4]
                    stacksize--
                }
            } else {
                pnext += incr
                stack[so + stacksize - 1] = pnext
            }
        }
        return stacksize - 1
    }

    /** cv::minAreaRect of integer points. */
    fun minAreaRect(xs: IntArray, ys: IntArray, n: Int): RotRect {
        val h = convexHull(xs, ys, n)
        val hn = h.size
        val px = FloatArray(hn) { xs[h[it]].toFloat() }
        val py = FloatArray(hn) { ys[h[it]].toFloat() }
        var angle = -Math.PI / 2
        var cx = 0f
        var cy = 0f
        var w = 0f
        var ht = 0f
        if (hn > 2) {
            val out = rotatingCalipers(px, py, hn)
            cx = out[0] + (out[2] + out[4]) * 0.5f
            cy = out[1] + (out[3] + out[5]) * 0.5f
            w = sqrt(out[4].toDouble() * out[4] + out[5].toDouble() * out[5]).toFloat()
            ht = sqrt(out[2].toDouble() * out[2] + out[3].toDouble() * out[3]).toFloat()
            if (out[2] == 0f && out[3] > 0f) {
                val t = w; w = ht; ht = t
            } else {
                angle = -StrictMath.atan2(out[2].toDouble(), out[3].toDouble())
            }
        } else if (hn == 2) {
            cx = (px[0] + px[1]) * 0.5f
            cy = (py[0] + py[1]) * 0.5f
            val dx = (px[0] - px[1]).toDouble()
            val dy = (py[0] - py[1]).toDouble()
            w = 0f
            ht = sqrt(dx * dx + dy * dy).toFloat()
            if (dx == 0.0) {
                val t = w; w = ht; ht = t
            } else if (dy < 0) {
                angle = StrictMath.atan2(dy, dx)
                val t = w; w = ht; ht = t
            } else if (dy > 0) {
                angle = -StrictMath.atan2(dx, dy)
            }
        } else if (hn == 1) {
            cx = px[0]
            cy = py[0]
        }
        return RotRect(cx, cy, w, ht, (angle * 180 / Math.PI).toFloat())
    }

    /** rotatingCalipers(CALIPERS_MINAREARECT) for a counter-clockwise hull: corner, vector1, vector2. */
    private fun rotatingCalipers(px: FloatArray, py: FloatArray, n: Int): FloatArray {
        var minarea = Float.MAX_VALUE
        val vx = FloatArray(n)
        val vy = FloatArray(n)
        val inv = FloatArray(n)
        var left = 0
        var bottom = 0
        var right = 0
        var top = 0
        var leftX = px[0]
        var rightX = px[0]
        var topY = py[0]
        var bottomY = py[0]
        var p0x = px[0]
        var p0y = py[0]
        for (i in 0 until n) {
            if (p0x < leftX) { leftX = p0x; left = i }
            if (p0x > rightX) { rightX = p0x; right = i }
            if (p0y > topY) { topY = p0y; top = i }
            if (p0y < bottomY) { bottomY = p0y; bottom = i }
            val j = if (i + 1 < n) i + 1 else 0
            val dx = (px[j] - p0x).toDouble()
            val dy = (py[j] - p0y).toDouble()
            vx[i] = dx.toFloat()
            vy[i] = dy.toFloat()
            inv[i] = (1.0 / sqrt(dx * dx + dy * dy)).toFloat()
            p0x = px[j]
            p0y = py[j]
        }
        var baseA = 1f // orientation of a counter-clockwise hull
        var baseB = 0f
        val seq = intArrayOf(bottom, right, top, left)
        val rvx = FloatArray(4)
        val rvy = FloatArray(4)
        var bLeft = 0
        var bBottom = 0
        var bA = 0f
        var bB = 0f
        var bW = 0f
        var bH = 0f
        for (k in 0 until n) {
            rvx[0] = vx[seq[0]]; rvy[0] = vy[seq[0]]
            rvx[1] = vy[seq[1]]; rvy[1] = -vx[seq[1]] // rotate90CW
            rvx[2] = -vx[seq[2]]; rvy[2] = -vy[seq[2]] // rotate180
            rvx[3] = -vy[seq[3]]; rvy[3] = vx[seq[3]] // rotate90CCW
            var main = 0
            for (i in 1 until 4) {
                // firstVecIsRight(rot[i], rot[main])
                val tx = rvy[i]
                val ty = -rvx[i]
                if (tx * rvx[main] + ty * rvy[main] < 0) main = i
            }
            val pi = seq[main]
            val leadX = vx[pi] * inv[pi]
            val leadY = vy[pi] * inv[pi]
            when (main) {
                0 -> { baseA = leadX; baseB = leadY }
                1 -> { baseA = leadY; baseB = -leadX }
                2 -> { baseA = -leadX; baseB = -leadY }
                else -> { baseA = -leadY; baseB = leadX }
            }
            seq[main] += 1
            if (seq[main] == n) seq[main] = 0

            var dx = px[seq[1]] - px[seq[3]]
            var dy = py[seq[1]] - py[seq[3]]
            val width = dx * baseA + dy * baseB
            dx = px[seq[2]] - px[seq[0]]
            dy = py[seq[2]] - py[seq[0]]
            val height = -dx * baseB + dy * baseA
            val area = width * height
            if (area <= minarea) {
                minarea = area
                bLeft = seq[3]
                bA = baseA
                bW = width
                bB = baseB
                bH = height
                bBottom = seq[0]
            }
        }
        val a1 = bA
        val b1 = bB
        val a2 = -bB
        val b2 = bA
        val c1 = a1 * px[bLeft] + py[bLeft] * b1
        val c2 = a2 * px[bBottom] + py[bBottom] * b2
        val idet = 1f / (a1 * b2 - a2 * b1)
        val ox = (c1 * b2 - c2 * b1) * idet
        val oy = (a1 * c2 - a2 * c1) * idet
        return floatArrayOf(ox, oy, a1 * bW, b1 * bW, a2 * bH, b2 * bH)
    }

    /** cv::boxPoints (RotatedRect::points): x0,y0..x3,y3 */
    fun boxPoints(r: RotRect): FloatArray {
        val ang = r.angle.toDouble() * Math.PI / 180.0
        val b = StrictMath.cos(ang).toFloat() * 0.5f
        val a = StrictMath.sin(ang).toFloat() * 0.5f
        val ah = a * r.height
        val aw = a * r.width
        val bh = b * r.height
        val bw = b * r.width
        return floatArrayOf(
            r.cx - ah - bw, r.cy + bh - aw,
            r.cx + ah - bw, r.cy - bh - aw,
            r.cx + ah + bw, r.cy - bh + aw,
            r.cx - ah + bw, r.cy + bh + aw,
        )
    }

    /**
     * rapidocr's DBPostProcess.get_mini_boxes: the min-area rectangle's corners sorted
     * (stable) by x, then taken as [top-left, top-right, bottom-right, bottom-left].
     * Returns the 8 coordinates and the rectangle's shorter side.
     */
    fun miniBox(xs: IntArray, ys: IntArray, n: Int): Pair<FloatArray, Float> {
        val r = minAreaRect(xs, ys, n)
        val p = boxPoints(r)
        val order = intArrayOf(0, 1, 2, 3)
        // insertion sort is stable, like Python's sorted
        for (i in 1 until 4) {
            val v = order[i]
            var j = i - 1
            while (j >= 0 && p[order[j] * 2] > p[v * 2]) {
                order[j + 1] = order[j]; j--
            }
            order[j + 1] = v
        }
        val i1: Int
        val i4: Int
        if (p[order[1] * 2 + 1] > p[order[0] * 2 + 1]) {
            i1 = 0; i4 = 1
        } else {
            i1 = 1; i4 = 0
        }
        val i2: Int
        val i3: Int
        if (p[order[3] * 2 + 1] > p[order[2] * 2 + 1]) {
            i2 = 2; i3 = 3
        } else {
            i2 = 3; i3 = 2
        }
        val box = FloatArray(8)
        val sel = intArrayOf(order[i1], order[i2], order[i3], order[i4])
        for (k in 0 until 4) {
            box[2 * k] = p[sel[k] * 2]
            box[2 * k + 1] = p[sel[k] * 2 + 1]
        }
        return box to minOf(r.width, r.height)
    }
}
