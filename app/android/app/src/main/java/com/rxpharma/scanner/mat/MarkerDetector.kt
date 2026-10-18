package com.rxpharma.scanner.mat

import kotlin.math.atan2
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.min

/** An 8-bit luminance image, row-major (what a camera's Y plane is). */
class LumaFrame(val width: Int, val height: Int, val data: ByteArray) {
    init {
        require(data.size >= width * height) { "frame data is smaller than ${width}x$height" }
    }
}

/**
 * An ArUco marker found in a frame. [corners] are the outer corners of its black border in frame
 * pixels, in the marker's own order: top-left, top-right, bottom-right, bottom-left as printed
 * (whatever way the marker is turned in the picture).
 */
class DetectedMarker(val id: Int, val corners: List<Pt>) {
    val centre: Pt get() = Pt(corners.sumOf { it.x } / 4, corners.sumOf { it.y } / 4)

    /** The average side in pixels. */
    val side: Double get() = (0 until 4).sumOf { corners[it].dist(corners[(it + 1) % 4]) } / 4
}

/**
 * Finds the mat's ArUco markers (DICT_4X4_50, ids 0-7) in a preview frame, in plain Kotlin: shrink,
 * threshold against the local average, take each dark blob that is a square-ish quadrilateral, sample
 * its 6x6 cell grid (one black border cell, 4x4 payload) and match the payload against
 * [ArucoDictionary] in all four turns. No OpenCV, and fast enough for a live preview.
 */
class MarkerDetector(private val maxSide: Int = 800) {

    fun detect(frame: LumaFrame): List<DetectedMarker> {
        val step = max(1, ceil(max(frame.width, frame.height).toDouble() / maxSide).toInt())
        val w = max(1, frame.width / step)
        val h = max(1, frame.height / step)
        if (w < 24 || h < 24) return emptyList()
        val gray = shrink(frame, step, w, h)
        val dark = threshold(gray, w, h)
        val found = HashMap<Int, DetectedMarker>()
        for (quad in candidates(dark, w, h)) {
            val marker = decode(gray, w, h, quad) ?: continue
            val scaled = DetectedMarker(marker.id, marker.corners.map { Pt((it.x + 0.5) * step - 0.5, (it.y + 0.5) * step - 0.5) })
            val old = found[scaled.id]
            if (old == null || scaled.side > old.side) found[scaled.id] = scaled
        }
        return found.values.sortedBy { it.id }
    }

    private fun shrink(f: LumaFrame, step: Int, w: Int, h: Int): IntArray {
        val out = IntArray(w * h)
        val area = step * step
        for (y in 0 until h) for (x in 0 until w) {
            var s = 0
            for (dy in 0 until step) {
                val row = (y * step + dy) * f.width + x * step
                for (dx in 0 until step) s += f.data[row + dx].toInt() and 0xFF
            }
            out[y * w + x] = s / area
        }
        return out
    }

    /** Dark = clearly below the average of its surroundings (a window about a tenth of the picture wide). */
    private fun threshold(g: IntArray, w: Int, h: Int): BooleanArray {
        val integral = LongArray((w + 1) * (h + 1))
        for (y in 0 until h) {
            var run = 0L
            for (x in 0 until w) {
                run += g[y * w + x]
                integral[(y + 1) * (w + 1) + x + 1] = integral[y * (w + 1) + x + 1] + run
            }
        }
        val half = (max(8, min(w, h) / 20))
        val global = 0.6 * otsu(g)       // black ink, even where a window is all ink
        val out = BooleanArray(w * h)
        for (y in 0 until h) {
            val y0 = max(0, y - half)
            val y1 = min(h, y + half + 1)
            for (x in 0 until w) {
                val x0 = max(0, x - half)
                val x1 = min(w, x + half + 1)
                val n = (x1 - x0) * (y1 - y0)
                val sum = integral[y1 * (w + 1) + x1] - integral[y0 * (w + 1) + x1] - integral[y1 * (w + 1) + x0] + integral[y0 * (w + 1) + x0]
                val mean = sum.toDouble() / n
                val v = g[y * w + x]
                out[y * w + x] = v < mean * 0.85 - 4 || v < global
            }
        }
        return out
    }

    private fun otsu(g: IntArray): Double {
        val hist = IntArray(256)
        for (v in g) hist[v.coerceIn(0, 255)]++
        val total = g.size.toDouble()
        var sumAll = 0.0
        for (i in 0 until 256) sumAll += i * hist[i].toDouble()
        var wB = 0.0
        var sumB = 0.0
        var best = 0.0
        var threshold = 127.0
        for (t in 0 until 256) {
            wB += hist[t]
            if (wB == 0.0) continue
            val wF = total - wB
            if (wF == 0.0) break
            sumB += t * hist[t].toDouble()
            val between = wB * wF * ((sumB / wB) - ((sumAll - sumB) / wF)).let { it * it }
            if (between > best) { best = between; threshold = t.toDouble() }
        }
        return threshold
    }

    /** Quads (clockwise on screen) that dark blobs of marker size outline. */
    private fun candidates(dark: BooleanArray, w: Int, h: Int): List<List<Pt>> {
        val seen = BooleanArray(w * h)
        val queue = IntArray(w * h)
        val quads = ArrayList<List<Pt>>()
        val minSide = max(10, min(w, h) / 40)
        val maxSide = min(w, h) * 0.8
        for (start in 0 until w * h) {
            if (!dark[start] || seen[start]) continue
            var head = 0
            var tail = 0
            queue[tail++] = start
            seen[start] = true
            var minX = w; var maxX = 0; var minY = h; var maxY = 0
            val border = IntList()
            while (head < tail) {
                val p = queue[head++]
                val x = p % w
                val y = p / w
                if (x < minX) minX = x
                if (x > maxX) maxX = x
                if (y < minY) minY = y
                if (y > maxY) maxY = y
                var edge = false
                for (k in 0 until 4) {
                    val nx = x + DX[k]
                    val ny = y + DY[k]
                    if (nx < 0 || ny < 0 || nx >= w || ny >= h) { edge = true; continue }
                    val q = ny * w + nx
                    if (!dark[q]) { edge = true; continue }
                    if (!seen[q]) { seen[q] = true; queue[tail++] = q }
                }
                if (edge) border.add(p)
            }
            val bw = maxX - minX + 1
            val bh = maxY - minY + 1
            val touches = minX == 0 || minY == 0 || maxX == w - 1 || maxY == h - 1
            if (touches || bw < minSide || bh < minSide || bw > maxSide || bh > maxSide) continue
            if (tail < 0.25 * bw * bh * 0.5) continue      // too thin or sparse to be a marker's border
            quadOf(border, w)?.let { quads += it }
        }
        return quads
    }

    private fun quadOf(border: IntList, w: Int): List<Pt>? {
        val n = border.size
        if (n < 12) return null
        val xs = IntArray(n) { border[it] % w }
        val ys = IntArray(n) { border[it] / w }
        val hull = convexHull(xs, ys)
        if (hull.size < 4) return null
        val cx = hull.sumOf { it.x } / hull.size
        val cy = hull.sumOf { it.y } / hull.size
        val p0 = hull.maxBy { (it.x - cx) * (it.x - cx) + (it.y - cy) * (it.y - cy) }
        val p2 = hull.maxBy { it.dist(p0) }
        fun side(p: Pt) = (p2.x - p0.x) * (p.y - p0.y) - (p2.y - p0.y) * (p.x - p0.x)
        val p1 = hull.filter { side(it) > 0 }.maxByOrNull { side(it) } ?: return null
        val p3 = hull.filter { side(it) < 0 }.minByOrNull { side(it) } ?: return null
        val quad = listOf(p0, p1, p2, p3).sortedBy { atan2(it.y - cy, it.x - cx) }
        val quadArea = area(quad)
        val hullArea = area(hull)
        if (hullArea < 100 || quadArea / hullArea < 0.88) return null
        val sides = (0 until 4).map { quad[it].dist(quad[(it + 1) % 4]) }
        if (sides.min() < 8 || sides.min() / sides.max() < 0.4) return null
        return quad
    }

    private fun area(poly: List<Pt>): Double {
        var s = 0.0
        for (i in poly.indices) {
            val a = poly[i]
            val b = poly[(i + 1) % poly.size]
            s += a.x * b.y - b.x * a.y
        }
        return kotlin.math.abs(s) / 2
    }

    /** Andrew's monotone chain; returns the hull in order. */
    private fun convexHull(xs: IntArray, ys: IntArray): List<Pt> {
        val idx = xs.indices.sortedWith(compareBy({ xs[it] }, { ys[it] }))
        fun cross(o: Int, a: Int, b: Int): Long =
            (xs[a] - xs[o]).toLong() * (ys[b] - ys[o]) - (ys[a] - ys[o]).toLong() * (xs[b] - xs[o])
        val hull = ArrayList<Int>()
        for (i in idx) {
            while (hull.size >= 2 && cross(hull[hull.size - 2], hull[hull.size - 1], i) <= 0) hull.removeAt(hull.size - 1)
            hull += i
        }
        val lower = hull.size + 1
        for (i in idx.reversed().drop(1)) {
            while (hull.size >= lower && cross(hull[hull.size - 2], hull[hull.size - 1], i) <= 0) hull.removeAt(hull.size - 1)
            hull += i
        }
        hull.removeAt(hull.size - 1)
        return hull.map { Pt(xs[it].toDouble(), ys[it].toDouble()) }
    }

    /** Reads the quad's cell grid; the marker, with corners in its own order, or null. */
    private fun decode(g: IntArray, w: Int, h: Int, quad: List<Pt>): DetectedMarker? {
        val sq = Homography.squareToQuad(quad) ?: return null
        val cells = DoubleArray(36)
        for (r in 0 until 6) for (c in 0 until 6) {
            var s = 0.0
            var n = 0
            for (oy in SAMPLE) for (ox in SAMPLE) {
                val p = sq.apply((c + 0.5 + ox) / 6.0, (r + 0.5 + oy) / 6.0)
                val px = p.x.toInt()
                val py = p.y.toInt()
                if (px < 0 || py < 0 || px >= w || py >= h) return null
                s += g[py * w + px]
                n++
            }
            cells[r * 6 + c] = s / n
        }
        var lo = cells.min()
        var hi = cells.max()
        if (hi - lo < 40) return null
        var t = (lo + hi) / 2
        repeat(4) {
            val below = cells.filter { it <= t }
            val above = cells.filter { it > t }
            if (below.isEmpty() || above.isEmpty()) return null
            lo = below.average()
            hi = above.average()
            t = (lo + hi) / 2
        }
        var wrongBorder = 0
        for (r in 0 until 6) for (c in 0 until 6) {
            if ((r == 0 || r == 5 || c == 0 || c == 5) && cells[r * 6 + c] > t) wrongBorder++
        }
        if (wrongBorder > 3) return null
        var code = 0
        for (r in 1..4) for (c in 1..4) code = (code shl 1) or (if (cells[r * 6 + c] > t) 1 else 0)
        val (id, turn) = ArucoDictionary.match(code) ?: return null
        // the marker is turned `turn` quarter turns clockwise relative to how it is printed, so its own
        // top-left corner is quad[turn]
        return DetectedMarker(id, List(4) { quad[(turn + it) % 4] })
    }

    private class IntList {
        var a = IntArray(64)
        var size = 0
        fun add(v: Int) {
            if (size == a.size) a = a.copyOf(size * 2)
            a[size++] = v
        }

        operator fun get(i: Int) = a[i]
    }

    private companion object {
        val DX = intArrayOf(1, -1, 0, 0)
        val DY = intArrayOf(0, 0, 1, -1)
        val SAMPLE = doubleArrayOf(-0.2, 0.0, 0.2)
    }
}
