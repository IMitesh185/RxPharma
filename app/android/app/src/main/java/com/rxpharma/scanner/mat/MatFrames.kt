package com.rxpharma.scanner.mat

/** What the preview analysis saw, turned upright, with the guide's verdict on it. */
class MatFrameInfo(
    val guidance: MatGuidance?,
    val overlay: List<SlotQuad>?,
    /** Size of the upright frame the points are in. */
    val frameWidth: Int,
    val frameHeight: Int,
) {
    companion object {
        val EMPTY = MatFrameInfo(null, null, 0, 0)
    }
}

/** Turning what an analysis frame saw into the upright picture the person is looking at. */
object FrameRotation {
    /** The frame's size once turned upright. */
    fun size(width: Int, height: Int, rotationDegrees: Int): Pair<Int, Int> =
        if (rotationDegrees % 180 == 0) width to height else height to width

    /** A point of a [width] x [height] frame that must be turned [rotationDegrees] clockwise to be upright. */
    fun point(p: Pt, width: Int, height: Int, rotationDegrees: Int): Pt = when ((rotationDegrees % 360 + 360) % 360) {
        90 -> Pt(height - p.y, p.x)
        180 -> Pt(width - p.x, height - p.y)
        270 -> Pt(p.y, width - p.x)
        else -> p
    }

    fun markers(markers: List<DetectedMarker>, width: Int, height: Int, rotationDegrees: Int): List<DetectedMarker> =
        if (rotationDegrees % 360 == 0) markers
        else markers.map { m -> DetectedMarker(m.id, m.corners.map { point(it, width, height, rotationDegrees) }) }
}
