package com.rxpharma.ocr

import kotlin.math.ceil
import kotlin.math.floor

/**
 * rapidocr's text-detection post-processing (`DBPostProcess` with thresh 0.3, box_thresh
 * 0.5, max_candidates 1000, unclip_ratio 1.6, 2x2 dilation, "fast" score), then
 * `TextDetector.filter_tag_det_res` and `RapidOCR.sorted_boxes`.
 */
internal object DbPostProcess {
    const val THRESH = 0.3f
    const val BOX_THRESH = 0.5
    const val MAX_CANDIDATES = 1000
    const val UNCLIP_RATIO = 1.6
    const val MIN_SIZE = 3

    /**
     * [pred] is the h x w probability map; [srcW] x [srcH] the image detection ran on.
     * Returns boxes (x0,y0..x3,y3, integral float32 values) in reading order.
     */
    fun boxes(pred: FloatArray, w: Int, h: Int, srcW: Int, srcH: Int): List<FloatArray> {
        val raw = boxesFromBitmap(pred, dilate(pred, w, h), w, h, srcW.toDouble(), srcH.toDouble())
        return sortedBoxes(filterTagDetRes(raw, srcW, srcH))
    }

    /** segmentation = pred > thresh, then cv2.dilate with a 2x2 kernel (anchor at its centre (1, 1)). */
    fun dilate(pred: FloatArray, w: Int, h: Int): ByteArray {
        val out = ByteArray(w * h)
        for (y in 0 until h) {
            val r = y * w
            val up = r - w
            for (x in 0 until w) {
                var on = pred[r + x] > THRESH
                if (!on && x > 0) on = pred[r + x - 1] > THRESH
                if (!on && y > 0) {
                    on = pred[up + x] > THRESH || (x > 0 && pred[up + x - 1] > THRESH)
                }
                if (on) out[r + x] = 1
            }
        }
        return out
    }

    /** DBPostProcess.boxes_from_bitmap: int16 boxes in source coordinates (not yet ordered/clipped). */
    fun boxesFromBitmap(pred: FloatArray, mask: ByteArray, w: Int, h: Int, destW: Double, destH: Double): List<IntArray> {
        val contours = CvContours.findList(mask, w, h)
        val num = minOf(contours.size, MAX_CANDIDATES)
        val out = ArrayList<IntArray>()
        for (index in 0 until num) {
            val c = contours[index]
            val n = c.size / 2
            val xs = IntArray(n) { c[2 * it] }
            val ys = IntArray(n) { c[2 * it + 1] }
            val (points, sside) = CvGeometry.miniBox(xs, ys, n)
            if (sside < MIN_SIZE) continue
            val score = boxScoreFast(pred, w, h, points)
            if (BOX_THRESH > score) continue
            val expanded = unclip(points) ?: continue
            val m = expanded.size / 2
            val ex = IntArray(m) { expanded[2 * it].toInt() }
            val ey = IntArray(m) { expanded[2 * it + 1].toInt() }
            val (box, sside2) = CvGeometry.miniBox(ex, ey, m)
            if (sside2 < MIN_SIZE + 2) continue
            val r = IntArray(8)
            for (k in 0 until 4) {
                r[2 * k] = scale(box[2 * k], w, destW)
                r[2 * k + 1] = scale(box[2 * k + 1], h, destH)
            }
            out.add(r)
        }
        return out
    }

    /** np.clip(np.round(v / size * dest), 0, dest) with v / size in float32, the rest in float64. */
    private fun scale(v: Float, size: Int, dest: Double): Int {
        val q = v / size.toFloat()
        val r = Math.rint(q.toDouble() * dest).coerceIn(0.0, dest)
        return r.toFloat().toInt().toShort().toInt()
    }

    /** DBPostProcess.box_score_fast: mean probability inside the box polygon. */
    fun boxScoreFast(pred: FloatArray, w: Int, h: Int, box: FloatArray): Double {
        var minX = box[0]; var maxX = box[0]; var minY = box[1]; var maxY = box[1]
        for (k in 1 until 4) {
            minX = minOf(minX, box[2 * k]); maxX = maxOf(maxX, box[2 * k])
            minY = minOf(minY, box[2 * k + 1]); maxY = maxOf(maxY, box[2 * k + 1])
        }
        val xmin = floor(minX).toInt().coerceIn(0, w - 1)
        val xmax = ceil(maxX).toInt().coerceIn(0, w - 1)
        val ymin = floor(minY).toInt().coerceIn(0, h - 1)
        val ymax = ceil(maxY).toInt().coerceIn(0, h - 1)
        val mw = xmax - xmin + 1
        val mh = ymax - ymin + 1
        val vx = IntArray(4) { (box[2 * it] - xmin.toFloat()).toInt() }
        val vy = IntArray(4) { (box[2 * it + 1] - ymin.toFloat()).toInt() }
        val mask = ByteArray(mw * mh)
        CvFillPoly.fill(mask, mw, mh, vx, vy, 4)
        var sum = 0.0
        var count = 0
        for (yy in 0 until mh) {
            val pr = (ymin + yy) * w + xmin
            val mr = yy * mw
            for (xx in 0 until mw) {
                if (mask[mr + xx].toInt() != 0) {
                    sum += pred[pr + xx]
                    count++
                }
            }
        }
        return if (count == 0) 0.0 else sum * (1.0 / count)
    }

    /** DBPostProcess.unclip: shapely area/length, then pyclipper's round offset of the truncated corners. */
    fun unclip(box: FloatArray): LongArray? {
        val distance = ringArea(box) * UNCLIP_RATIO / ringLength(box)
        val px = LongArray(4) { box[2 * it].toLong() }
        val py = LongArray(4) { box[2 * it + 1].toLong() }
        return ClipperOffset.roundOffset(px, py, distance)
    }

    /** GEOS Area::ofRing for the closed ring p0..p3,p0 (shoelace with the x0 shift). */
    fun ringArea(b: FloatArray): Double {
        val x0 = b[0].toDouble()
        var p1y = b[1].toDouble()
        var p2x = b[2].toDouble() - x0
        var p2y = b[3].toDouble()
        var sum = 0.0
        for (i in 1 until 4) {
            val p0y = p1y
            val p1x = p2x
            p1y = p2y
            val nxt = (i + 1) % 4
            p2x = b[2 * nxt].toDouble() - x0
            p2y = b[2 * nxt + 1].toDouble()
            sum += p1x * (p0y - p2y)
        }
        return kotlin.math.abs(sum / 2.0)
    }

    /** GEOS Length::ofLine for the closed ring p0..p3,p0. */
    fun ringLength(b: FloatArray): Double {
        var len = 0.0
        var x0 = b[0].toDouble()
        var y0 = b[1].toDouble()
        for (i in 1..4) {
            val k = i % 4
            val x1 = b[2 * k].toDouble()
            val y1 = b[2 * k + 1].toDouble()
            val dx = x1 - x0
            val dy = y1 - y0
            len += Math.sqrt(dx * dx + dy * dy)
            x0 = x1
            y0 = y1
        }
        return len
    }

    /** TextDetector.filter_tag_det_res: order clockwise, clip into the image, drop boxes 3 px or thinner. */
    fun filterTagDetRes(boxes: List<IntArray>, imgW: Int, imgH: Int): List<FloatArray> {
        val out = ArrayList<FloatArray>()
        for (b in boxes) {
            val box = orderPointsClockwise(b)
            for (k in 0 until 4) {
                box[2 * k] = minOf(maxOf(box[2 * k], 0f), (imgW - 1).toFloat()).toInt().toFloat()
                box[2 * k + 1] = minOf(maxOf(box[2 * k + 1], 0f), (imgH - 1).toFloat()).toInt().toFloat()
            }
            val rectW = CvCrop.norm(box, 0, 1).toInt()
            val rectH = CvCrop.norm(box, 0, 3).toInt()
            if (rectW <= 3 || rectH <= 3) continue
            out.add(box)
        }
        return out
    }

    /** order_points_clockwise: two left-most (stable by x) split by y into tl/bl, the others into tr/br. */
    fun orderPointsClockwise(b: IntArray): FloatArray {
        val idx = intArrayOf(0, 1, 2, 3)
        for (i in 1 until 4) {
            val v = idx[i]
            var j = i - 1
            while (j >= 0 && b[2 * idx[j]] > b[2 * v]) {
                idx[j + 1] = idx[j]; j--
            }
            idx[j + 1] = v
        }
        val (tl, bl) = if (b[2 * idx[1] + 1] < b[2 * idx[0] + 1]) idx[1] to idx[0] else idx[0] to idx[1]
        val (tr, br) = if (b[2 * idx[3] + 1] < b[2 * idx[2] + 1]) idx[3] to idx[2] else idx[2] to idx[3]
        val out = FloatArray(8)
        for ((k, p) in intArrayOf(tl, tr, br, bl).withIndex()) {
            out[2 * k] = b[2 * p].toFloat()
            out[2 * k + 1] = b[2 * p + 1].toFloat()
        }
        return out
    }

    /** RapidOCR.sorted_boxes: by top-left (y, x), then one pass swapping neighbours on the same line (< 10 px). */
    fun sortedBoxes(boxes: List<FloatArray>): List<FloatArray> {
        val list = boxes.sortedWith(compareBy<FloatArray>({ it[1] }, { it[0] })).toMutableList()
        for (i in 0 until list.size - 1) {
            val a = list[i]
            val b = list[i + 1]
            if (kotlin.math.abs(b[1] - a[1]) < 10 && b[0] < a[0]) {
                list[i] = b
                list[i + 1] = a
            }
        }
        return list
    }
}
