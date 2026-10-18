package com.rxpharma.ocr

import java.io.File
import java.util.zip.CRC32
import javax.imageio.ImageIO

/** Test helpers: the models from the app's assets and the strip images from test resources. */
internal object TestFixtures {
    val modelsDir: File by lazy {
        val path = System.getProperty("rx.models") ?: error("system property rx.models is not set")
        File(path).also { require(it.isDirectory) { "models folder not found: $it" } }
    }

    fun model(name: String): ByteArray = File(modelsDir, name).readBytes()

    fun reader(threads: Int = 4): StripReader = StripReader(
        model("ch_PP-OCRv3_det_infer.onnx"),
        model("ch_ppocr_mobile_v2.0_cls_infer.onnx"),
        model("ch_PP-OCRv3_rec_infer.onnx"),
        threads,
    )

    fun text(resource: String): String =
        (TestFixtures::class.java.classLoader.getResource(resource) ?: error("missing resource $resource")).readText(Charsets.UTF_8)

    /** Decodes an image resource to ARGB pixels, as the app would hand them over from a Bitmap. */
    fun image(resource: String): RgbImage {
        val url = TestFixtures::class.java.classLoader.getResource(resource) ?: error("missing resource $resource")
        val img = url.openStream().use { ImageIO.read(it) } ?: error("cannot decode $resource")
        val argb = img.getRGB(0, 0, img.width, img.height, null, 0, img.width)
        return RgbImage(img.width, img.height, argb)
    }

    /** CRC32 of the R,G,B bytes row by row (what make_references.py records as rgbCrc32). */
    fun rgbCrc(image: RgbImage): Long {
        val bytes = ByteArray(image.argb.size * 3)
        for ((i, p) in image.argb.withIndex()) {
            bytes[3 * i] = (p shr 16).toByte()
            bytes[3 * i + 1] = (p shr 8).toByte()
            bytes[3 * i + 2] = p.toByte()
        }
        return CRC32().apply { update(bytes) }.value
    }
}
