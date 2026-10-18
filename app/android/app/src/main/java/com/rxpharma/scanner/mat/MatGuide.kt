package com.rxpharma.scanner.mat

import kotlin.math.abs
import kotlin.math.acos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** How readable the text will be on the still, from the size of the markers in the preview. */
enum class TextQuality { UNKNOWN, TOO_SMALL, OK, GOOD }

/** What the guide tells the person about the mat in the preview (see [MatGuide.assess]). */
data class MatGuidance(
    val markersFound: Int,
    val markersExpected: Int,
    val foundIds: Set<Int>,
    /** On the still the phone will take (scaled up from the preview). */
    val pxPerMm: Double,
    val textPx: Double,
    val textQuality: TextQuality,
    /** How much of the preview the mat covers, 0-1. */
    val fill: Double,
    val inFrame: Boolean,
    val tiltDeg: Double,
    val ready: Boolean,
    val headline: String,
    val hint: String,
)

/** One slot's outline in preview pixels. */
class SlotQuad(val slot: Int, val corners: List<Pt>)

object MatGuide {
    const val TEXT_MM = 2.0
    const val MIN_TEXT_PX = 20.0
    const val GOOD_TEXT_PX = 30.0
    const val MAX_TILT_DEG = 15.0
    const val MIN_FILL = 0.30
    private const val EDGE_MARGIN = 0.01

    /**
     * Looks at the markers [detected] in a preview frame of [frameWidth] x [frameHeight] and says whether to
     * shoot. [stillScale] is how much bigger the final still is than the preview (long side ratio), so the
     * text height is that of the photo that will be sent. Three markers are tolerated by the server but
     * not called ready: the person is asked for all four.
     */
    fun assess(detected: List<DetectedMarker>, layout: MatLayout, frameWidth: Int, frameHeight: Int, stillScale: Double = 1.0): MatGuidance {
        val byIndex = arrayOfNulls<DetectedMarker>(4)
        for (m in detected) {
            val i = layout.markerIndexOf(m.id)
            if (i >= 0 && (byIndex[i] == null || m.side > byIndex[i]!!.side)) byIndex[i] = m
        }
        val found = byIndex.filterNotNull()
        val n = found.size
        val headline = "Detected $n/4 markers"
        if (n == 0) {
            return MatGuidance(0, 4, emptySet(), 0.0, 0.0, TextQuality.UNKNOWN, 0.0, false, 0.0, false, headline,
                "Point the camera at the mat so all four corner markers show.")
        }
        val pxPerMm = found.sumOf { it.side } / n / MatLayout.MARKER_MM * stillScale
        val textPx = pxPerMm * TEXT_MM
        val quality = when {
            textPx < MIN_TEXT_PX -> TextQuality.TOO_SMALL
            textPx < GOOD_TEXT_PX -> TextQuality.OK
            else -> TextQuality.GOOD
        }
        val ids = found.map { it.id }.toSet()
        if (n < 3) {
            return MatGuidance(n, 4, ids, pxPerMm, textPx, quality, 0.0, false, 0.0, false, headline,
                "Move so all four corner markers are in view.")
        }
        val outer = estimate(byIndex.mapIndexed { i, m -> m?.corners?.get(i) })      // marker i's own corner i faces out of the sheet
        val centres = estimate(byIndex.map { it?.centre })
        val fill = polygonArea(outer) / (frameWidth.toDouble() * frameHeight)
        val mx = frameWidth * EDGE_MARGIN
        val my = frameHeight * EDGE_MARGIN
        val inFrame = outer.all { it.x >= mx && it.x <= frameWidth - mx && it.y >= my && it.y <= frameHeight - my }
        val tilt = tilt(centres, layout)
        val ready = n == 4 && inFrame && quality != TextQuality.TOO_SMALL && tilt <= MAX_TILT_DEG && fill >= MIN_FILL
        val hint = when {
            n < 4 -> "Move so all four corner markers are in view."
            !inFrame -> "Part of the mat is cut off. Move back a little."
            quality == TextQuality.TOO_SMALL -> "Too far: the text would be only ${textPx.roundToInt()} px high (need ${MIN_TEXT_PX.roundToInt()}). Move closer."
            fill < MIN_FILL -> "Move closer: the mat should fill more of the picture."
            tilt > MAX_TILT_DEG -> "Hold the phone flat above the mat (tilted ${tilt.roundToInt()} degrees)."
            quality == TextQuality.OK -> "Ready. Text will be ${textPx.roundToInt()} px high; a little closer reads better."
            else -> "Ready."
        }
        return MatGuidance(n, 4, ids, pxPerMm, textPx, quality, fill, inFrame, tilt, ready, headline, hint)
    }

    /** The slots outlined in preview pixels, fitted to the markers seen (3 or 4); null with fewer. */
    fun overlay(detected: List<DetectedMarker>, layout: MatLayout): List<SlotQuad>? {
        val src = ArrayList<Pt>()
        val dst = ArrayList<Pt>()
        var seen = 0
        for (m in detected) {
            val i = layout.markerIndexOf(m.id)
            if (i < 0) continue
            seen++
            src += layout.markerCornersMm(i)
            dst += m.corners
        }
        if (seen < 3) return null
        val h = Homography.fit(src, dst) ?: return null
        return (1..layout.slots).map { n -> SlotQuad(n, layout.slotCornersMm(n).map { h.apply(it) }) }
    }

    /** Fills in one missing point of four (given in marker order TL, TR, BR, BL) as a parallelogram. */
    private fun estimate(pts: List<Pt?>): List<Pt> {
        val missing = pts.indexOfFirst { it == null }
        if (missing < 0) return pts.map { it!! }
        val a = pts[(missing + 1) % 4]!!
        val b = pts[(missing + 3) % 4]!!
        val opposite = pts[(missing + 2) % 4]!!
        return pts.mapIndexed { i, p -> if (i == missing) a + b - opposite else p!! }
    }

    /** Foreshortening: how much shorter the mat looks one way than the other, as an angle. */
    private fun tilt(c: List<Pt>, layout: MatLayout): Double {
        val spanX = layout.widthMm - 2 * (MatLayout.MARGIN_MM + MatLayout.MARKER_MM / 2)
        val spanY = layout.heightMm - 2 * (MatLayout.MARGIN_MM + MatLayout.MARKER_MM / 2)
        val sx = (c[0].dist(c[1]) + c[3].dist(c[2])) / 2 / spanX
        val sy = (c[0].dist(c[3]) + c[1].dist(c[2])) / 2 / spanY
        if (sx <= 0 || sy <= 0) return 0.0
        val ratio = min(sx, sy) / max(sx, sy)
        return Math.toDegrees(acos(ratio.coerceIn(0.0, 1.0)))
    }

    private fun polygonArea(p: List<Pt>): Double {
        var s = 0.0
        for (i in p.indices) {
            val a = p[i]
            val b = p[(i + 1) % p.size]
            s += a.x * b.y - b.x * a.y
        }
        return abs(s) / 2
    }
}
