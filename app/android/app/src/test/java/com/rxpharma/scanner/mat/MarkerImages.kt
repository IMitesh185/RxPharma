package com.rxpharma.scanner.mat

import kotlin.math.cos
import kotlin.math.sin

/** Renders ArUco markers onto a synthetic "photo" (a white sheet under uneven light), for detector tests. */
object MarkerImages {
    private const val INK = 25
    private const val PAPER = 235

    /** The quad (TL, TR, BR, BL of the printed marker) of a square [side] px wide turned [degrees] clockwise about ([cx], [cy]). */
    fun square(cx: Double, cy: Double, side: Double, degrees: Double, topShrink: Double = 1.0): List<Pt> {
        val h = side / 2
        val local = listOf(Pt(-h * topShrink, -h), Pt(h * topShrink, -h), Pt(h, h), Pt(-h, h))
        val a = Math.toRadians(degrees)
        return local.map { Pt(cx + it.x * cos(a) - it.y * sin(a), cy + it.x * sin(a) + it.y * cos(a)) }
    }

    /** [markers]: marker id with the image quad its printed corners land on. */
    fun render(width: Int, height: Int, markers: List<Pair<Int, List<Pt>>>, noise: Int = 0, shade: Boolean = true): LumaFrame {
        val data = ByteArray(width * height)
        val rnd = java.util.Random(7)
        for (y in 0 until height) for (x in 0 until width) {
            var v = PAPER * (if (shade) 0.80 + 0.20 * x / width else 1.0)
            if (noise > 0) v += rnd.nextInt(2 * noise + 1) - noise
            data[y * width + x] = v.toInt().coerceIn(0, 255).toByte()
        }
        for ((id, quad) in markers) draw(data, width, height, grid(id), quad)
        return LumaFrame(width, height, data)
    }

    /** A "marker" whose inner cells are [bits] (row-major 16 bits, 1 = white), drawn like a real one. */
    fun renderBits(width: Int, height: Int, bits: Int, quad: List<Pt>): LumaFrame {
        val data = ByteArray(width * height) { PAPER.toByte() }
        draw(data, width, height, Array(4) { r -> IntArray(4) { c -> (bits shr (15 - (r * 4 + c))) and 1 } }, quad)
        return LumaFrame(width, height, data)
    }

    private fun grid(id: Int) = ArucoDictionary.grid(id)

    private fun draw(data: ByteArray, w: Int, h: Int, inner: Array<IntArray>, quad: List<Pt>) {
        val inv = Homography.squareToQuad(quad)!!.inverse()!!
        val minX = quad.minOf { it.x }.toInt().coerceAtLeast(0)
        val maxX = quad.maxOf { it.x }.toInt().coerceAtMost(w - 1)
        val minY = quad.minOf { it.y }.toInt().coerceAtLeast(0)
        val maxY = quad.maxOf { it.y }.toInt().coerceAtMost(h - 1)
        for (y in minY..maxY) for (x in minX..maxX) {
            val p = inv.apply(x.toDouble(), y.toDouble())
            if (p.x < 0 || p.x >= 1 || p.y < 0 || p.y >= 1) continue
            val c = (p.x * 6).toInt()
            val r = (p.y * 6).toInt()
            val white = r in 1..4 && c in 1..4 && inner[r - 1][c - 1] == 1
            val base = if (white) PAPER else INK
            data[y * w + x] = base.toByte()
        }
    }
}
