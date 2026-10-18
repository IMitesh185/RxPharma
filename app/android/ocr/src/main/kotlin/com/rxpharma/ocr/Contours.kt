package com.rxpharma.ocr

/**
 * `cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)`: OpenCV's Suzuki border
 * following on a zero-padded copy, outer and hole borders alike, points simplified to
 * direction changes, contours returned newest-first exactly as OpenCV lists them.
 */
internal object CvContours {
    private val DX = intArrayOf(1, 1, 0, -1, -1, -1, 0, 1)
    private val DY = intArrayOf(0, -1, -1, -1, 0, 1, 1, 1)
    private const val NEW: Byte = 2
    private const val RIGHT: Byte = -126 // 2 | 0x80

    /** [mask] is w*h, non-zero = foreground. Each contour is x0,y0,x1,y1,... */
    fun findList(mask: ByteArray, w: Int, h: Int): List<IntArray> {
        val pw = w + 2
        val ph = h + 2
        val img = ByteArray(pw * ph)
        for (y in 0 until h) {
            val src = y * w
            val dst = (y + 1) * pw + 1
            for (x in 0 until w) if (mask[src + x].toInt() != 0) img[dst + x] = 1
        }
        val delta = IntArray(8) { DX[it] + DY[it] * pw }
        val found = ArrayList<IntArray>()
        val width = pw - 1
        val height = ph - 1
        var y = 1
        while (y < height) {
            var x = 1
            var prev = 0
            val row = y * pw
            while (x < width) {
                var p = img[row + x].toInt()
                while (p == prev) {
                    x++
                    if (x >= width) break
                    p = img[row + x].toInt()
                }
                if (x >= width) break
                var isHole = false
                var start = true
                if (!(prev == 0 && p == 1)) {
                    if (p != 0 || prev < 1) start = false else isHole = true
                }
                if (start) {
                    val sx = x - if (isHole) 1 else 0
                    found.add(fetch(img, delta, sx, y, pw, isHole))
                    x += 1
                    prev = img[row + x - 1].toInt()
                } else {
                    prev = p
                    x++
                }
            }
            y++
        }
        found.reverse()
        return found
    }

    private class Points {
        var a = IntArray(32)
        var n = 0
        fun add(x: Int, y: Int) {
            if (n + 2 > a.size) a = a.copyOf(a.size * 2)
            a[n++] = x
            a[n++] = y
        }
    }

    /** icvFetchContourEx with CHAIN_APPROX_SIMPLE; points are in unpadded coordinates. */
    private fun fetch(img: ByteArray, delta: IntArray, startX: Int, startY: Int, pw: Int, isHole: Boolean): IntArray {
        val pts = Points()
        val i0 = startY * pw + startX
        var ptX = startX - 1
        var ptY = startY - 1
        var sEnd = if (isHole) 0 else 4
        var s = sEnd
        var i1: Int
        do {
            s = (s - 1) and 7
            i1 = i0 + delta[s]
        } while (img[i1].toInt() == 0 && s != sEnd)

        if (s == sEnd) {
            img[i0] = RIGHT
            pts.add(ptX, ptY)
        } else {
            var i3 = i0
            var prevS = s xor 4
            while (true) {
                sEnd = s
                var i4 = i3
                while (s < 15) {
                    s++
                    i4 = i3 + delta[s and 7]
                    if (img[i4].toInt() != 0) break
                }
                s = s and 7
                if ((s - 1).toUInt() < sEnd.toUInt()) {
                    img[i3] = RIGHT
                } else if (img[i3].toInt() == 1) {
                    img[i3] = NEW
                }
                if (s != prevS) pts.add(ptX, ptY)
                prevS = s
                ptX += DX[s]
                ptY += DY[s]
                if (i4 == i0 && i3 == i1) break
                i3 = i4
                s = (s + 4) and 7
            }
        }
        return pts.a.copyOf(pts.n)
    }
}
