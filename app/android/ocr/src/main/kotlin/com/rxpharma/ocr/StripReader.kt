package com.rxpharma.ocr

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.min

/**
 * @property maxSide the long side is capped to this many pixels before reading (Pillow's
 *   bicubic resample, exactly as the PC caps a strip photo); 0 or less reads at full size.
 * @property detectRotation find the upright orientation of a photo taken at any rotation.
 */
data class ReadOptions(val maxSide: Int = 2000, val detectRotation: Boolean = true)

/**
 * One line of text. [box] holds 8 floats x0,y0..x3,y3 in INPUT image pixel coordinates:
 * the line's top-left, top-right, bottom-right and bottom-left corners as the text reads
 * (for a rotated photo the first point is the text's top-left, not the photo's).
 */
class TextLine(val text: String, val score: Float, val box: FloatArray) {
    override fun toString(): String = "TextLine(\"$text\", score=$score)"
}

/**
 * @property lines recognised lines in reading order (rapidocr's `sorted_boxes`).
 * @property angle clockwise rotation (0/90/180/270) applied to the input before reading.
 * @property millis wall time of "prepare", "detect", "classify", "recognise" and "total".
 */
class ReadResult(val lines: List<TextLine>, val angle: Int, val millis: Map<String, Long>) {
    val text: String get() = lines.joinToString("\n") { it.text }
}

/**
 * Reads the printed text of a medicine strip with the PC's PP-OCRv3 models and the PC's
 * pipeline (rapidocr_onnxruntime 1.2.3 as `rxpharma` calls it), so a phone reading and a
 * PC reading of the same photo agree.
 *
 * The models are the ONNX files the PC ships: detection, the optional 0/180 line
 * classifier and recognition (its dictionary is read from the model's metadata). The
 * sessions are created once here; [threads] is ONNX Runtime's intra-op thread count.
 *
 * One instance must be used from one thread at a time: [read] reuses its buffers between
 * calls. Create one reader per worker thread, or serialise the calls. [close] it when done.
 */
class StripReader(
    detModel: ByteArray,
    clsModel: ByteArray?,
    recModel: ByteArray,
    threads: Int = 2,
) : AutoCloseable {

    companion object {
        const val VERSION = "ppocr-v3-mobile/1"

        private const val DET_LIMIT_SIDE = 736
        private const val MIN_HEIGHT = 30
        private const val WIDTH_HEIGHT_RATIO = 8.0
        private const val TEXT_SCORE = 0.5
        private const val CLS_THRESH = 0.9f
        private const val BATCH = 6
        private const val LINE_HEIGHT = 48
        private const val CLS_WIDTH = 192
        private val DET_SCALE = (1.0 / 255.0).toFloat()
        private val DET_MEAN = floatArrayOf(0.485.toFloat(), 0.456.toFloat(), 0.406.toFloat())
        private val DET_STD = floatArrayOf(0.229.toFloat(), 0.224.toFloat(), 0.225.toFloat())
    }

    private val env: OrtEnvironment = OrtEnvironment.getEnvironment()
    private val det: OrtSession
    private val cls: OrtSession?
    private val rec: OrtSession
    private val ctc: CtcDecoder
    private var detBuffer: FloatBuffer? = null
    private var closed = false

    init {
        require(threads > 0) { "threads must be positive" }
        det = session(detModel, threads)
        cls = clsModel?.let { session(it, threads) }
        rec = session(recModel, threads)
        val dictionary = OnnxMetadata.read(recModel)["character"]
            ?: throw IllegalArgumentException("the recognition model carries no \"character\" dictionary")
        ctc = CtcDecoder(CtcDecoder.splitLines(dictionary))
    }

    private fun session(model: ByteArray, threads: Int): OrtSession =
        OrtSession.SessionOptions().use { opts ->
            opts.setIntraOpNumThreads(threads)
            opts.setInterOpNumThreads(1)
            opts.setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
            opts.setCPUArenaAllocator(false)
            env.createSession(model, opts)
        }

    /** The lines on one strip photo, in reading order. */
    fun read(image: RgbImage, options: ReadOptions = ReadOptions()): ReadResult {
        check(!closed) { "reader is closed" }
        val clock = Clock()
        val t0 = System.nanoTime()

        val capped = clock.time("prepare") { cap(image, options.maxSide) }
        var angle = 0
        var pass = detectPass(capped, clock)
        if (options.detectRotation && !pass.wholeImage && mostlyTall(pass.boxes)) {
            angle = 90
            val turned = clock.time("prepare") { capped.rotateClockwise(90) }
            pass = detectPass(turned, clock)
        }
        val upsideDown = classify(pass.crops, clock)
        if (options.detectRotation && cls != null && upsideDown.count { it } * 2 > upsideDown.size) {
            angle = (angle + 180) % 360
            val turned = clock.time("prepare") { pass.image.rotateClockwise(180) }
            pass = detectPass(turned, clock)
            classify(pass.crops, clock)
        }
        val texts = clock.time("recognise") { recognise(pass.crops) }

        val sx = image.width.toDouble() / capped.width
        val sy = image.height.toDouble() / capped.height
        val lines = ArrayList<TextLine>()
        for (i in pass.boxes.indices) {
            val r = texts[i]
            if (r.score >= TEXT_SCORE) {
                val box = toInput(pass.boxes[i], angle, capped.width, capped.height, sx, sy, pass.wholeImage)
                lines.add(TextLine(r.text, r.score.toFloat(), box))
            }
        }
        val millis = LinkedHashMap<String, Long>()
        for (k in listOf("prepare", "detect", "classify", "recognise")) millis[k] = clock.ms(k)
        millis["total"] = (System.nanoTime() - t0) / 1_000_000
        return ReadResult(lines, angle, millis)
    }

    override fun close() {
        if (closed) return
        closed = true
        det.close()
        cls?.close()
        rec.close()
        detBuffer = null
    }

    internal class Clock {
        @PublishedApi
        internal val ns = HashMap<String, Long>()
        inline fun <T> time(key: String, block: () -> T): T {
            val t = System.nanoTime()
            try {
                return block()
            } finally {
                ns[key] = (ns[key] ?: 0L) + (System.nanoTime() - t)
            }
        }
        fun ms(key: String): Long = (ns[key] ?: 0L) / 1_000_000
    }

    /** One orientation's boxes and crops. [wholeImage]: rapidocr skipped detection (too flat/wide). */
    private class Pass(val image: Rgb, val boxes: List<FloatArray>, val crops: MutableList<Rgb>, val wholeImage: Boolean)

    /** mailbox.ocr._prepare: cap the long side with Pillow's resize (BICUBIC), sizes truncated. */
    internal fun cap(image: RgbImage, maxSide: Int): Rgb {
        val longSide = max(image.width, image.height)
        if (maxSide <= 0 || longSide <= maxSide) return Rgb.of(image)
        val scale = maxSide.toDouble() / longSide
        val w = max(1, (image.width * scale).toInt())
        val h = max(1, (image.height * scale).toInt())
        return PilResize.bicubic(image, w, h)
    }

    private fun detectPass(img: Rgb, clock: Clock): Pass = clock.time("detect") {
        val w = img.width
        val h = img.height
        if (h <= MIN_HEIGHT || w.toDouble() / h > WIDTH_HEIGHT_RATIO) {
            val box = floatArrayOf(0f, 0f, w.toFloat(), 0f, w.toFloat(), h.toFloat(), 0f, h.toFloat())
            Pass(img, listOf(box), mutableListOf(img), true)
        } else {
            val boxes = detect(img)
            Pass(img, boxes, boxes.mapTo(ArrayList()) { CvCrop.rotateCrop(img, it) }, false)
        }
    }

    /** TextDetector: DetResizeForTest(736, "min") + NormalizeImage on the RGB array + DB post-processing. */
    internal fun detect(img: Rgb): List<FloatArray> {
        val map = detectionMap(img) ?: return emptyList()
        return DbPostProcess.boxes(map.pred, map.width, map.height, img.width, img.height)
    }

    internal class DetMap(val pred: FloatArray, val width: Int, val height: Int)

    /** The detection model's probability map for [img] (null when the resized size is empty). */
    internal fun detectionMap(img: Rgb): DetMap? {
        val buf = detInput(img) ?: return null
        val pred = run(det, buf.first, longArrayOf(1, 3, buf.third.toLong(), buf.second.toLong())).first
        return DetMap(pred, buf.second, buf.third)
    }

    /** The normalised CHW input tensor for [img] and its width and height. */
    internal fun detInput(img: Rgb): Triple<FloatBuffer, Int, Int>? {
        val h = img.height
        val w = img.width
        val ratio = if (min(h, w) < DET_LIMIT_SIDE) {
            if (h < w) DET_LIMIT_SIDE.toDouble() / h else DET_LIMIT_SIDE.toDouble() / w
        } else {
            1.0
        }
        val rh = (Math.rint((h * ratio).toInt() / 32.0) * 32).toInt()
        val rw = (Math.rint((w * ratio).toInt() / 32.0) * 32).toInt()
        if (rw <= 0 || rh <= 0) return null
        val resized = CvResize.linear(img, rw, rh)
        val plane = rw * rh
        val buf = detBuffer(3 * plane)
        val px = resized.px
        for (c in 0 until 3) {
            val mean = DET_MEAN[c]
            val std = DET_STD[c]
            var s = c
            for (i in 0 until plane) {
                buf.put(c * plane + i, ((px[s].toInt() and 0xFF).toFloat() * DET_SCALE - mean) / std)
                s += 3
            }
        }
        return Triple(buf, rw, rh)
    }

    private fun detBuffer(size: Int): FloatBuffer {
        var b = detBuffer
        if (b == null || b.capacity() < size) {
            b = ByteBuffer.allocateDirect(size * 4).order(ByteOrder.nativeOrder()).asFloatBuffer()
            detBuffer = b
        }
        b!!.clear()
        b.limit(size)
        return b
    }

    /** Runs a single-input model; returns the first output's values and shape. */
    private fun run(session: OrtSession, input: FloatBuffer, shape: LongArray): Pair<FloatArray, LongArray> {
        input.rewind()
        OnnxTensor.createTensor(env, input, shape).use { tensor ->
            session.run(mapOf(session.inputNames.first() to tensor)).use { result ->
                val out = result.get(0) as OnnxTensor
                val fb = out.floatBuffer
                val values = if (fb.hasArray() && fb.arrayOffset() == 0 && fb.array().size == fb.remaining()) {
                    fb.array()
                } else {
                    FloatArray(fb.remaining()).also { fb.get(it) }
                }
                return values to out.info.shape
            }
        }
    }

    private fun directFloats(size: Int): FloatBuffer =
        ByteBuffer.allocateDirect(size * 4).order(ByteOrder.nativeOrder()).asFloatBuffer()

    /** Writes cv2.resize(img, (rw, 48)) normalised as (x/255 - 0.5)/0.5, CHW, into slot [slot] of width [width]. */
    private fun putLine(buf: FloatBuffer, slot: Int, width: Int, crop: Rgb, rw: Int) {
        val resized = CvResize.linear(crop, rw, LINE_HEIGHT)
        val px = resized.px
        val plane = LINE_HEIGHT * width
        val base = slot * 3 * plane
        for (y in 0 until LINE_HEIGHT) {
            for (x in 0 until rw) {
                val s = (y * rw + x) * 3
                val o = base + y * width + x
                for (c in 0 until 3) {
                    buf.put(o + c * plane, ((px[s + c].toInt() and 0xFF).toFloat() / 255f - 0.5f) / 0.5f)
                }
            }
        }
    }

    private fun stableOrderByRatio(crops: List<Rgb>): IntArray {
        val ratios = DoubleArray(crops.size) { crops[it].width / crops[it].height.toDouble() }
        return crops.indices.sortedBy { ratios[it] }.toIntArray()
    }

    /** TextClassifier: crops labelled "180" with score > 0.9 are turned in place; returns the "180" flags. */
    internal fun classify(crops: MutableList<Rgb>, clock: Clock = Clock()): BooleanArray {
        val session = cls ?: return BooleanArray(crops.size)
        return clock.time("classify") {
            val n = crops.size
            val flags = BooleanArray(n)
            val order = stableOrderByRatio(crops)
            for (beg in 0 until n step BATCH) {
                val end = min(n, beg + BATCH)
                val count = end - beg
                val buf = directFloats(count * 3 * LINE_HEIGHT * CLS_WIDTH)
                for (k in 0 until count) {
                    val crop = crops[order[beg + k]]
                    val want = ceil(LINE_HEIGHT * (crop.width / crop.height.toDouble()))
                    val rw = if (want > CLS_WIDTH) CLS_WIDTH else want.toInt()
                    putLine(buf, k, CLS_WIDTH, crop, rw)
                }
                val (probs, shape) = run(session, buf, longArrayOf(count.toLong(), 3, LINE_HEIGHT.toLong(), CLS_WIDTH.toLong()))
                val labels = shape[1].toInt()
                for (k in 0 until count) {
                    var best = 0
                    for (c in 1 until labels) if (probs[k * labels + c] > probs[k * labels + best]) best = c
                    val idx = order[beg + k]
                    flags[idx] = best == 1
                    if (best == 1 && probs[k * labels + best] > CLS_THRESH) crops[idx] = crops[idx].rotateClockwise(180)
                }
            }
            flags
        }
    }

    /** TextRecognizer: batches of 6 by width ratio, each padded to int(48 * its widest ratio). */
    internal fun recognise(crops: List<Rgb>): Array<CtcDecoder.Decoded> {
        val n = crops.size
        val out = arrayOfNulls<CtcDecoder.Decoded>(n)
        val order = stableOrderByRatio(crops)
        for (beg in 0 until n step BATCH) {
            val end = min(n, beg + BATCH)
            val count = end - beg
            var maxWh = 0.0
            for (k in beg until end) {
                val c = crops[order[k]]
                maxWh = max(maxWh, c.width * 1.0 / c.height)
            }
            val width = (LINE_HEIGHT * maxWh).toInt()
            val buf = directFloats(count * 3 * LINE_HEIGHT * width)
            for (k in 0 until count) {
                val crop = crops[order[beg + k]]
                val want = ceil(LINE_HEIGHT * (crop.width / crop.height.toDouble()))
                val rw = if (want > width) width else want.toInt()
                putLine(buf, k, width, crop, rw)
            }
            val (probs, shape) = run(rec, buf, longArrayOf(count.toLong(), 3, LINE_HEIGHT.toLong(), width.toLong()))
            val steps = shape[1].toInt()
            val classes = shape[2].toInt()
            for (k in 0 until count) out[order[beg + k]] = ctc.decode(probs, k * steps * classes, steps, classes)
        }
        @Suppress("UNCHECKED_CAST")
        return out as Array<CtcDecoder.Decoded>
    }

    /** Boxes taller than wide outnumber wider than tall ones (near-square boxes don't vote). */
    private fun mostlyTall(boxes: List<FloatArray>): Boolean {
        var tall = 0
        var wide = 0
        for (b in boxes) {
            val w = CvCrop.norm(b, 0, 1)
            val h = CvCrop.norm(b, 0, 3)
            if (h >= 1.5f * w) tall++ else if (w >= 1.5f * h) wide++
        }
        return tall > wide
    }

    /** A box of the rotated, capped image read -> the caller's image coordinates. */
    private fun toInput(b: FloatArray, angle: Int, cw: Int, ch: Int, sx: Double, sy: Double, extents: Boolean): FloatArray {
        val e = if (extents) 0 else 1 // pixel indices run to size - 1; whole-image extents to size
        val out = FloatArray(8)
        for (k in 0 until 4) {
            val x = b[2 * k].toDouble()
            val y = b[2 * k + 1].toDouble()
            val xc: Double
            val yc: Double
            when (angle) {
                90 -> { xc = y; yc = ch - e - x }
                180 -> { xc = cw - e - x; yc = ch - e - y }
                270 -> { xc = cw - e - y; yc = x }
                else -> { xc = x; yc = y }
            }
            out[2 * k] = (xc * sx).toFloat()
            out[2 * k + 1] = (yc * sy).toFloat()
        }
        return out
    }
}
