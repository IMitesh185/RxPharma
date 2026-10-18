package com.rxpharma.ocr

/**
 * pyclipper's `PyclipperOffset().AddPath(box, JT_ROUND, ET_CLOSEDPOLYGON).Execute(d)` for
 * one closed polygon (Clipper 6.4.2 ClipperOffset with the default arc tolerance 0.25).
 *
 * Clipper finishes with a union; for the single convex outline offset here that union
 * only drops duplicate and collinear vertices and ends the path at the top-right vertex
 * (smallest y, then largest x). That is reproduced instead of a general union, so the
 * hull rapidocr takes next starts at the same vertex as on the PC.
 */
internal object ClipperOffset {
    private const val ARC_TOLERANCE = 0.25
    private const val PI = 3.141592653589793238
    private const val TWO_PI = PI * 2

    private class Out {
        var x = LongArray(64)
        var y = LongArray(64)
        var n = 0
        fun add(px: Long, py: Long) {
            if (n == x.size) {
                x = x.copyOf(n * 2); y = y.copyOf(n * 2)
            }
            x[n] = px; y[n] = py; n++
        }
    }

    /** Clipper's Round: half away from zero. */
    private fun round(v: Double): Long = if (v < 0) (v - 0.5).toLong() else (v + 0.5).toLong()

    /** Returns x0,y0,x1,y1,... or null when the path collapses (fewer than 3 distinct points). */
    fun roundOffset(px: LongArray, py: LongArray, delta: Double): LongArray? {
        val n = px.size
        if (n == 0) return null
        // AddPath: drop a closing duplicate and consecutive duplicates
        var high = n - 1
        while (high > 0 && px[0] == px[high] && py[0] == py[high]) high--
        val cx = LongArray(high + 1)
        val cy = LongArray(high + 1)
        cx[0] = px[0]; cy[0] = py[0]
        var j = 0
        for (i in 1..high) {
            if (cx[j] != px[i] || cy[j] != py[i]) {
                j++
                cx[j] = px[i]; cy[j] = py[i]
            }
        }
        if (j < 2) return null
        val len = j + 1
        // FixOrientations: a single closed path is reversed when its area is negative
        if (area(cx, cy, len) < 0) {
            cx.reverse(0, len); cy.reverse(0, len)
        }
        val out = Out()
        if (kotlin.math.abs(delta) < 1e-20) {
            for (i in 0 until len) out.add(cx[i], cy[i])
            return pack(out)
        }
        val ad = kotlin.math.abs(delta)
        val y = if (ARC_TOLERANCE > ad * ARC_TOLERANCE) ad * ARC_TOLERANCE else ARC_TOLERANCE
        var steps = PI / StrictMath.acos(1 - y / ad)
        if (steps > ad * PI) steps = ad * PI
        var sin = StrictMath.sin(TWO_PI / steps)
        val cos = StrictMath.cos(TWO_PI / steps)
        val stepsPerRad = steps / TWO_PI
        if (delta < 0.0) sin = -sin

        val nx = DoubleArray(len)
        val ny = DoubleArray(len)
        for (i in 0 until len) {
            val k = if (i + 1 < len) i + 1 else 0
            if (cx[k] == cx[i] && cy[k] == cy[i]) {
                nx[i] = 0.0; ny[i] = 0.0
            } else {
                var dx = (cx[k] - cx[i]).toDouble()
                var dy = (cy[k] - cy[i]).toDouble()
                val f = 1 * 1.0 / Math.sqrt(dx * dx + dy * dy)
                dx *= f
                dy *= f
                nx[i] = dy; ny[i] = -dx
            }
        }
        var k = len - 1
        for (jj in 0 until len) {
            // OffsetPoint(jj, k)
            var sinA = nx[k] * ny[jj] - nx[jj] * ny[k]
            if (kotlin.math.abs(sinA * delta) < 1.0) {
                val cosA = nx[k] * nx[jj] + ny[jj] * ny[k]
                if (cosA > 0) {
                    out.add(round(cx[jj] + nx[k] * delta), round(cy[jj] + ny[k] * delta))
                    continue
                }
            } else if (sinA > 1.0) {
                sinA = 1.0
            } else if (sinA < -1.0) {
                sinA = -1.0
            }
            if (sinA * delta < 0) {
                out.add(round(cx[jj] + nx[k] * delta), round(cy[jj] + ny[k] * delta))
                out.add(cx[jj], cy[jj])
                out.add(round(cx[jj] + nx[jj] * delta), round(cy[jj] + ny[jj] * delta))
            } else {
                // DoRound(jj, k)
                val a = StrictMath.atan2(sinA, nx[k] * nx[jj] + ny[k] * ny[jj])
                val st = maxOf(round(stepsPerRad * kotlin.math.abs(a)).toInt(), 1)
                var x = nx[k]
                var yv = ny[k]
                for (i in 0 until st) {
                    out.add(round(cx[jj] + x * delta), round(cy[jj] + yv * delta))
                    val x2 = x
                    x = x * cos - sin * yv
                    yv = x2 * sin + yv * cos
                }
                out.add(round(cx[jj] + nx[jj] * delta), round(cy[jj] + ny[jj] * delta))
            }
            k = jj
        }
        return pack(out)
    }

    /** Clipper's FixupOutPolygon clean-up (duplicates, collinear vertices), then the path ends top-right. */
    private fun pack(o: Out): LongArray? {
        var n = o.n
        val x = o.x.copyOf(n)
        val y = o.y.copyOf(n)
        var changed = true
        while (changed && n >= 3) {
            changed = false
            var i = 0
            while (i < n && n >= 3) {
                val p = if (i == 0) n - 1 else i - 1
                val q = if (i == n - 1) 0 else i + 1
                val dup = (x[i] == x[q] && y[i] == y[q]) || (x[i] == x[p] && y[i] == y[p])
                val collinear = (y[p] - y[i]) * (x[i] - x[q]) == (x[p] - x[i]) * (y[i] - y[q])
                if (dup || collinear) {
                    System.arraycopy(x, i + 1, x, i, n - i - 1)
                    System.arraycopy(y, i + 1, y, i, n - i - 1)
                    n--
                    changed = true
                } else {
                    i++
                }
            }
        }
        if (n < 3) return null
        var top = 0
        for (i in 1 until n) if (y[i] < y[top] || (y[i] == y[top] && x[i] > x[top])) top = i
        val r = LongArray(n * 2)
        for (k in 0 until n) {
            val i = (top + 1 + k) % n
            r[2 * k] = x[i]; r[2 * k + 1] = y[i]
        }
        return r
    }

    private fun area(x: LongArray, y: LongArray, n: Int): Double {
        if (n < 3) return 0.0
        var a = 0.0
        var j = n - 1
        for (i in 0 until n) {
            a += (x[j].toDouble() + x[i]) * (y[j].toDouble() - y[i])
            j = i
        }
        return -a * 0.5
    }
}

/**
 * `cv2.fillPoly(mask, [pts], 1)` (LINE_8, shift 0): the outline drawn with OpenCV's
 * Bresenham iterator plus the 16.16 fixed-point scanline fill, clipping included.
 */
internal object CvFillPoly {
    private const val XY_SHIFT = 16
    private const val XY_ONE = 1L shl XY_SHIFT

    private class Edge(var y0: Int, var y1: Int, var x: Long, var dx: Long) {
        var next = -1
    }

    fun fill(mask: ByteArray, w: Int, h: Int, vx: IntArray, vy: IntArray, n: Int) {
        val edges = ArrayList<Edge>(n + 1)
        var p0x = vx[n - 1].toLong() shl XY_SHIFT
        var p0y = vy[n - 1].toLong()
        for (i in 0 until n) {
            val p1x = vx[i].toLong() shl XY_SHIFT
            val p1y = vy[i].toLong()
            val t = longArrayOf((p0x + (XY_ONE shr 1)) shr XY_SHIFT, p0y, (p1x + (XY_ONE shr 1)) shr XY_SHIFT, p1y)
            line(mask, w, h, t[0], t[1], t[2], t[3])
            var p0cy = p0y
            var p1cy = p1y
            if (t[0] !in 0 until w || t[2] !in 0 until w || t[1] !in 0 until h || t[3] !in 0 until h) {
                clipLine(w.toLong(), h.toLong(), t)
                if (t[1] != t[3]) {
                    p0cy = t[1]; p1cy = t[3]
                }
            }
            val p0cx = t[0] shl XY_SHIFT
            val p1cx = t[2] shl XY_SHIFT
            if (p0y != p1y) {
                val dx = (p1cx - p0cx) / (p1cy - p0cy)
                if (p0y < p1y) edges.add(Edge(p0y.toInt(), p1y.toInt(), p0cx + (p0y - p0cy) * dx, dx))
                else edges.add(Edge(p1y.toInt(), p0y.toInt(), p1cx + (p1y - p1cy) * dx, dx))
            }
            p0x = p1x
            p0y = p1y
        }
        fillEdges(mask, w, h, edges)
    }

    /** cv::clipLine on int64 end points t = [x1, y1, x2, y2]; false when fully outside. */
    private fun clipLine(w: Long, h: Long, t: LongArray): Boolean {
        val right = w - 1
        val bottom = h - 1
        if (w <= 0 || h <= 0) return false
        var x1 = t[0]; var y1 = t[1]; var x2 = t[2]; var y2 = t[3]
        var c1 = (if (x1 < 0) 1 else 0) + (if (x1 > right) 2 else 0) + (if (y1 < 0) 4 else 0) + (if (y1 > bottom) 8 else 0)
        var c2 = (if (x2 < 0) 1 else 0) + (if (x2 > right) 2 else 0) + (if (y2 < 0) 4 else 0) + (if (y2 > bottom) 8 else 0)
        if ((c1 and c2) == 0 && (c1 or c2) != 0) {
            var a: Long
            if ((c1 and 12) != 0) {
                a = if (c1 < 8) 0 else bottom
                x1 += ((a - y1).toDouble() * (x2 - x1) / (y2 - y1)).toLong()
                y1 = a
                c1 = (if (x1 < 0) 1 else 0) + (if (x1 > right) 2 else 0)
            }
            if ((c2 and 12) != 0) {
                a = if (c2 < 8) 0 else bottom
                x2 += ((a - y2).toDouble() * (x2 - x1) / (y2 - y1)).toLong()
                y2 = a
                c2 = (if (x2 < 0) 1 else 0) + (if (x2 > right) 2 else 0)
            }
            if ((c1 and c2) == 0 && (c1 or c2) != 0) {
                if (c1 != 0) {
                    a = if (c1 == 1) 0 else right
                    y1 += ((a - x1).toDouble() * (y2 - y1) / (x2 - x1)).toLong()
                    x1 = a
                    c1 = 0
                }
                if (c2 != 0) {
                    a = if (c2 == 1) 0 else right
                    y2 += ((a - x2).toDouble() * (y2 - y1) / (x2 - x1)).toLong()
                    x2 = a
                    c2 = 0
                }
            }
        }
        t[0] = x1; t[1] = y1; t[2] = x2; t[3] = y2
        return (c1 or c2) == 0
    }

    /** The Line() of drawing.cpp: LineIterator(connectivity 8, leftToRight) over the clipped segment. */
    private fun line(mask: ByteArray, w: Int, h: Int, ax: Long, ay: Long, bx: Long, by: Long) {
        val t = longArrayOf(ax, ay, bx, by)
        if (ax !in 0 until w || bx !in 0 until w || ay !in 0 until h || by !in 0 until h) {
            if (!clipLine(w.toLong(), h.toLong(), t)) return
        }
        var x1 = t[0].toInt(); var y1 = t[1].toInt()
        val x2 = t[2].toInt(); val y2 = t[3].toInt()
        var deltaX = 1
        var deltaY = 1
        var dx = x2 - x1
        var dy = y2 - y1
        if (dx < 0) {
            dx = -dx; dy = -dy; x1 = x2; y1 = y2
        }
        if (dy < 0) {
            dy = -dy; deltaY = -1
        }
        val vert = dy > dx
        if (vert) {
            var tmp = dx; dx = dy; dy = tmp
            tmp = deltaX; deltaX = deltaY; deltaY = tmp
        }
        var err = dx - (dy + dy)
        val plusDelta = dx + dx
        val minusDelta = -(dy + dy)
        var minusShift = deltaX
        var plusShift = 0
        var minusStep = 0
        var plusStep = deltaY
        val count = dx + 1
        if (vert) {
            var tmp = plusStep; plusStep = plusShift; plusShift = tmp
            tmp = minusStep; minusStep = minusShift; minusShift = tmp
        }
        var x = x1
        var y = y1
        for (i in 0 until count) {
            mask[y * w + x] = 1
            val m = if (err < 0) -1 else 0
            err += minusDelta + (plusDelta and m)
            x += minusShift + (plusShift and m)
            y += minusStep + (plusStep and m)
        }
    }

    private fun fillEdges(mask: ByteArray, w: Int, h: Int, list: ArrayList<Edge>) {
        val total = list.size
        if (total < 2) return
        var yMax = Int.MIN_VALUE
        var yMin = Int.MAX_VALUE
        var xMax = -1L
        var xMin = Long.MAX_VALUE
        for (e in list) {
            val x1 = e.x + (e.y1 - e.y0) * e.dx
            yMin = minOf(yMin, e.y0); yMax = maxOf(yMax, e.y1)
            xMin = minOf(xMin, e.x); xMax = maxOf(xMax, e.x)
            xMin = minOf(xMin, x1); xMax = maxOf(xMax, x1)
        }
        if (yMax < 0 || yMin >= h || xMax < 0 || xMin >= (w.toLong() shl XY_SHIFT)) return
        list.sortWith { a, b ->
            when {
                a.y0 != b.y0 -> a.y0.compareTo(b.y0)
                a.x != b.x -> a.x.compareTo(b.x)
                else -> a.dx.compareTo(b.dx)
            }
        }
        val edges = Array(total + 2) { if (it < total) list[it] else Edge(Int.MAX_VALUE, 0, 0, 0) }
        val head = total + 1 // the `tmp` node of drawing.cpp
        edges[head].next = -1
        val delta = XY_ONE - 1
        var i = 0
        var e = 0
        yMax = minOf(yMax, h)
        var y = edges[e].y0
        while (y < yMax) {
            var draw = 0
            val clipline = y < 0
            var prelast = head
            var last = edges[head].next
            while (last != -1 || edges[e].y0 == y) {
                if (last != -1 && edges[last].y1 == y) {
                    edges[prelast].next = edges[last].next
                    last = edges[last].next
                    continue
                }
                val keep = prelast
                if (last != -1 && (edges[e].y0 > y || edges[last].x < edges[e].x)) {
                    prelast = last
                    last = edges[last].next
                } else if (i < total) {
                    edges[prelast].next = e
                    edges[e].next = last
                    prelast = e
                    e = ++i
                } else {
                    break
                }
                if (draw != 0) {
                    if (!clipline) {
                        var x1: Int
                        var x2: Int
                        if (edges[keep].x > edges[prelast].x) {
                            x1 = ((edges[prelast].x + delta) shr XY_SHIFT).toInt()
                            x2 = (edges[keep].x shr XY_SHIFT).toInt()
                        } else {
                            x1 = ((edges[keep].x + delta) shr XY_SHIFT).toInt()
                            x2 = (edges[prelast].x shr XY_SHIFT).toInt()
                        }
                        if (x1 < w && x2 >= 0) {
                            if (x1 < 0) x1 = 0
                            if (x2 >= w) x2 = w - 1
                            val row = y * w
                            for (xx in x1..x2) mask[row + xx] = 1
                        }
                    }
                    edges[keep].x += edges[keep].dx
                    edges[prelast].x += edges[prelast].dx
                }
                draw = draw xor 1
            }
            // bubble-sort the active list by x
            var keepPrelast = -1
            do {
                prelast = head
                last = edges[head].next
                var lastExchange = -1
                while (last != keepPrelast && edges[last].next != -1) {
                    val te = edges[last].next
                    if (edges[last].x > edges[te].x) {
                        edges[prelast].next = te
                        edges[last].next = edges[te].next
                        edges[te].next = last
                        prelast = te
                        lastExchange = prelast
                    } else {
                        prelast = last
                        last = te
                    }
                }
                if (lastExchange == -1) break
                keepPrelast = lastExchange
            } while (keepPrelast != edges[head].next && keepPrelast != head)
            y++
        }
    }
}
