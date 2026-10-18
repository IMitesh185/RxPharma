package com.rxpharma.scanner.device

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Matrix
import android.graphics.Rect
import com.rxpharma.ocr.PhotoQuality
import com.rxpharma.ocr.ReadOptions
import com.rxpharma.ocr.RgbImage
import com.rxpharma.ocr.StripReader
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** What this phone read off one strip. [skipped] means the photo was too poor to try (see [quality]). */
data class Reading(
    val text: String,
    val angle: Int,
    val millis: Long,
    val crop: ByteArray?,
    val quality: PhotoQuality? = null,
    val skipped: Boolean = false,
)

/**
 * Reads strips on the phone with the same models the shop PC uses, so a phone never
 * needs the PC to read for it. The models load once (a few seconds) in the background
 * when the app starts; one read runs at a time.
 */
class StripScanner(private val context: Context) {
    private val mutex = Mutex()
    @Volatile private var reader: StripReader? = null

    private fun asset(name: String): ByteArray = context.assets.open("models/$name").use { it.readBytes() }

    private fun reader(): StripReader = reader ?: synchronized(this) {
        reader ?: StripReader(
            detModel = asset("ch_PP-OCRv3_det_infer.onnx"),
            clsModel = asset("ch_ppocr_mobile_v2.0_cls_infer.onnx"),
            recModel = asset("ch_PP-OCRv3_rec_infer.onnx"),
            threads = max(2, min(4, Runtime.getRuntime().availableProcessors() / 2)),
        ).also { reader = it }
    }

    suspend fun warmUp() = withContext(Dispatchers.Default) { mutex.withLock { reader() } }

    val version: String get() = StripReader.VERSION

    /** Read a photo already turned upright as the camera saw it. A hopeless photo (very
     *  blurry, dark or blown out) is not read unless [force]: the person retakes it instead. */
    suspend fun read(photo: Bitmap, force: Boolean = false): Reading = withContext(Dispatchers.Default) {
        mutex.withLock {
            val image = scaled(photo, MAX_SIDE)
            val pixels = IntArray(image.width * image.height)
            image.getPixels(pixels, 0, image.width, 0, 0, image.width, image.height)
            val rgb = RgbImage(image.width, image.height, pixels)
            val quality = PhotoQuality.assess(rgb)
            if (quality.hopeless && !force) return@withLock Reading("", 0, 0L, null, quality, skipped = true)
            val result = reader().read(rgb, ReadOptions(maxSide = MAX_SIDE))
            Reading(result.text, result.angle, result.millis["total"] ?: 0L, crop(image, result.lines.map { it.box }, result.angle), quality)
        }
    }

    /** The photo as a JPEG of at most [limit] bytes, [side] pixels on its longest side. */
    suspend fun jpeg(photo: Bitmap, limit: Int = PC_PHOTO_LIMIT, side: Int = MAX_SIDE): ByteArray? = withContext(Dispatchers.Default) {
        val image = scaled(photo, side)
        for (q in intArrayOf(88, 80, 70, 60)) {
            val bytes = ByteArrayOutputStream().use { out ->
                image.compress(Bitmap.CompressFormat.JPEG, q, out)
                out.toByteArray()
            }
            if (bytes.size <= limit) return@withContext bytes
        }
        null
    }

    /** A small picture of just the printed text, for a person to look at on the PC
     *  when the reading needs checking (about 30-60 KB). */
    private fun crop(image: Bitmap, boxes: List<FloatArray>, angle: Int): ByteArray? {
        if (boxes.isEmpty()) return null
        var left = Float.MAX_VALUE; var top = Float.MAX_VALUE; var right = 0f; var bottom = 0f
        for (b in boxes) for (i in 0 until 4) {
            left = min(left, b[2 * i]); right = max(right, b[2 * i])
            top = min(top, b[2 * i + 1]); bottom = max(bottom, b[2 * i + 1])
        }
        val padX = (right - left) * 0.05f
        val padY = (bottom - top) * 0.05f
        val r = Rect(
            max(0, (left - padX).roundToInt()), max(0, (top - padY).roundToInt()),
            min(image.width, (right + padX).roundToInt()), min(image.height, (bottom + padY).roundToInt()),
        )
        if (r.width() < 8 || r.height() < 8) return null
        var piece = Bitmap.createBitmap(image, r.left, r.top, r.width(), r.height())
        if (angle != 0) piece = Bitmap.createBitmap(piece, 0, 0, piece.width, piece.height, Matrix().apply { postRotate(angle.toFloat()) }, true)
        val small = scaled(piece, CROP_SIDE)
        return ByteArrayOutputStream().use { out ->
            small.compress(Bitmap.CompressFormat.JPEG, 80, out)
            out.toByteArray().takeIf { it.size <= 300 * 1024 }
        }
    }

    private fun scaled(source: Bitmap, side: Int): Bitmap {
        val longest = max(source.width, source.height)
        if (longest <= side) return source
        val f = side.toFloat() / longest
        return Bitmap.createScaledBitmap(source, (source.width * f).roundToInt(), (source.height * f).roundToInt(), true)
    }

    companion object {
        const val MAX_SIDE = 2000      // as the PC reads strips
        const val CROP_SIDE = 900
        const val PC_PHOTO_LIMIT = 1536 * 1024   // the server's limit for a photo it reads
    }
}
