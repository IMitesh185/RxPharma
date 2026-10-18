package com.rxpharma.scanner.mat

/**
 * The OpenCV ArUco dictionary DICT_4X4_50, for the eight marker ids the mats use (0-7).
 *
 * How the codes were produced: in the backend venv, `cv2.aruco.getPredefinedDictionary(DICT_4X4_50)` and
 * `cv2.aruco.generateImageMarker(dict, id, 60)` (cv2 5.0.0); each of the 6x6 cells of the rendered marker was
 * read (centre pixel, white = 1) and the inner 4x4 cells packed row-major, first cell = most significant bit.
 * That is the marker as printed (upright). The other three codes are the same 4x4 grid turned a quarter
 * turn clockwise, once, twice and three times - how the marker reads when it is photographed turned.
 * (OpenCV's own `bytesList` packs bits in another order; this table was read from rendered images so that
 * what the phone samples is what the backend's detector sees.)
 */
object ArucoDictionary {
    /** For each id 0..7: the code upright, turned 90, 180 and 270 degrees clockwise. */
    private val CODES = arrayOf(
        intArrayOf(0xb532, 0x12d7, 0x4cad, 0xeb48),
        intArrayOf(0x0f9a, 0xe2a6, 0x59f0, 0x6547),
        intArrayOf(0x332d, 0x887b, 0xb4cc, 0xde11),
        intArrayOf(0x9946, 0x3c83, 0x6299, 0xc13c),
        intArrayOf(0x549e, 0xcb85, 0x792a, 0xa1d3),
        intArrayOf(0x79cd, 0xed1b, 0xb39e, 0xd8b7),
        intArrayOf(0x9e2e, 0xbae1, 0x7479, 0x875d),
        intArrayOf(0xc4f2, 0x57c4, 0x4f23, 0x23ea),
    )

    val ids: IntRange = CODES.indices

    /** The 16-bit code of marker [id] when it appears turned [rotation] quarter turns clockwise (0-3). */
    fun code(id: Int, rotation: Int = 0): Int = CODES[id][rotation and 3]

    /** The (id, rotation) whose code is exactly [code], or null. */
    fun match(code: Int): Pair<Int, Int>? {
        for (id in CODES.indices) for (r in 0 until 4) if (CODES[id][r] == code) return id to r
        return null
    }

    /** The marker's inner 4x4 cells as printed, 1 = white, [row][column]. */
    fun grid(id: Int): Array<IntArray> {
        val c = code(id)
        return Array(4) { r -> IntArray(4) { col -> (c shr (15 - (r * 4 + col))) and 1 } }
    }
}

/** One printed mat: where its four corner markers and its slots are, in millimetres from the sheet's top-left. */
class MatLayout(
    val name: String,
    val label: String,
    val widthMm: Double,
    val heightMm: Double,
    val cols: Int,
    val rows: Int,
    /** Marker ids at the corners top-left, top-right, bottom-right, bottom-left. */
    val markerIds: List<Int>,
) {
    val slots: Int get() = cols * rows

    /** The marker at corner [index] (0 TL, 1 TR, 2 BR, 3 BL): its outer corners TL, TR, BR, BL in mm. */
    fun markerCornersMm(index: Int): List<Pt> {
        val x0 = if (index == 0 || index == 3) MARGIN_MM else widthMm - MARGIN_MM - MARKER_MM
        val y0 = if (index == 0 || index == 1) MARGIN_MM else heightMm - MARGIN_MM - MARKER_MM
        return listOf(Pt(x0, y0), Pt(x0 + MARKER_MM, y0), Pt(x0 + MARKER_MM, y0 + MARKER_MM), Pt(x0, y0 + MARKER_MM))
    }

    fun markerIndexOf(id: Int): Int = markerIds.indexOf(id)

    /** The slots' area: between the side margins, and clear of the marker rows at top and bottom. */
    val slotAreaLeft: Double get() = MARGIN_MM
    val slotAreaRight: Double get() = widthMm - MARGIN_MM
    val slotAreaTop: Double get() = SLOT_BAND_MM
    val slotAreaBottom: Double get() = heightMm - SLOT_BAND_MM

    /** The corners (TL, TR, BR, BL, mm) of slot [n], numbered row-major from 1 at the top-left. */
    fun slotCornersMm(n: Int): List<Pt> {
        require(n in 1..slots) { "slot $n is not on $name" }
        val col = (n - 1) % cols
        val row = (n - 1) / cols
        val cw = (slotAreaRight - slotAreaLeft) / cols
        val ch = (slotAreaBottom - slotAreaTop) / rows
        val x0 = slotAreaLeft + col * cw
        val y0 = slotAreaTop + row * ch
        return listOf(Pt(x0, y0), Pt(x0 + cw, y0), Pt(x0 + cw, y0 + ch), Pt(x0, y0 + ch))
    }

    companion object {
        const val MARKER_MM = 20.0
        const val MARGIN_MM = 10.0
        const val SLOT_BAND_MM = 34.0
    }
}

object MatLayouts {
    val A4_6 = MatLayout("a4-6", "A4 · 6 strips", 297.0, 210.0, cols = 2, rows = 3, markerIds = listOf(0, 1, 2, 3))
    val A3_20 = MatLayout("a3-20", "A3 · 20 strips", 420.0, 297.0, cols = 5, rows = 4, markerIds = listOf(4, 5, 6, 7))

    val all: List<MatLayout> = listOf(A4_6, A3_20)

    fun byName(name: String): MatLayout? = all.firstOrNull { it.name == name }
}
