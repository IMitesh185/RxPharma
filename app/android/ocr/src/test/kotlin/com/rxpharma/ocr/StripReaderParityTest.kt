package com.rxpharma.ocr

import org.junit.AfterClass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs
import kotlin.math.hypot

/**
 * Acceptance gate for the on-phone reader: every stored strip photo must read like the PC's
 * RapidOCR did (references.json): same orientation, same lines, same scores, same boxes,
 * and the same batch / expiry / MRP.
 */
class StripReaderParityTest {
    private class Ref(val file: String, val expectedAngle: Int, val lines: List<Map<String, Any?>>)

    private companion object {
        val refs: List<Ref> by lazy {
            Json.parse(TestFixtures.text("strips/references.json")).obj()["images"].list().map {
                val o = it.obj()
                Ref(o["file"] as String, o["expectedAngle"].int(), o["lines"].list().map { l -> l.obj() })
            }
        }
        val reader: StripReader by lazy { TestFixtures.reader() }
        val results: Map<String, ReadResult> by lazy {
            refs.associate { it.file to reader.read(TestFixtures.image("strips/${it.file}")) }
        }

        @JvmStatic
        @AfterClass
        fun close() {
            if (results.isNotEmpty()) reader.close()
        }

        /** The same line with the spacing ignored, the one thing the models are allowed to disagree about on soft photos. */
        fun squash(s: String) = s.filterNot { it.isWhitespace() }

        fun fields(text: String): Triple<String?, String?, String?> {
            val lines = text.lines().map { squash(it) }
            fun find(re: String) = lines.firstNotNullOfOrNull { Regex(re, RegexOption.IGNORE_CASE).find(it)?.groupValues?.get(1) }
            val batch = find("^B\\.?No\\.?([A-Z0-9]+)$")
            val exp = find("^EXP\\.?(\\d{2}/\\d{4})$")
            val mrp = find("^\\d?M\\.R\\.P\\.?(?:RS\\.?)?(\\d+\\.\\d{2})$")
            return Triple(batch, exp, mrp)
        }
    }

    @Test
    fun orientationMatchesThePcReader() {
        for (ref in refs) {
            assertEquals("angle of ${ref.file}", ref.expectedAngle, results.getValue(ref.file).angle)
        }
    }

    @Test
    fun sameLinesAsThePcReader() {
        for (ref in refs) {
            val got = results.getValue(ref.file).lines.map { squash(it.text) }
            val want = ref.lines.map { squash(it["text"] as String) }
            assertEquals("lines of ${ref.file}", want, got)
        }
    }

    @Test
    fun sharpPhotosReadWithIdenticalSpacing() {
        for (ref in refs.filter { !it.file.contains("soft") }) {
            val got = results.getValue(ref.file).lines.map { it.text }
            assertEquals("lines of ${ref.file}", ref.lines.map { it["text"] as String }, got)
        }
    }

    @Test
    fun scoresStayCloseToThePcScores() {
        for (ref in refs) {
            val got = results.getValue(ref.file).lines
            assertEquals(ref.lines.size, got.size)
            for ((i, l) in ref.lines.withIndex()) {
                val d = abs(got[i].score - l["score"].num())
                assertTrue("score of line $i of ${ref.file} differs by $d", d < 0.02)
            }
        }
    }

    @Test
    fun boxesLandOnTheSameTextInTheStoredPhoto() {
        for (ref in refs) {
            val got = results.getValue(ref.file).lines
            assertEquals(ref.lines.size, got.size)
            for ((i, l) in ref.lines.withIndex()) {
                val want = (l["boxInput"].list()).flatMap { p -> p.list().map { (it as Double).toFloat() } }
                for (k in 0 until 4) {
                    val d = hypot((got[i].box[2 * k] - want[2 * k]).toDouble(), (got[i].box[2 * k + 1] - want[2 * k + 1]).toDouble())
                    assertTrue("corner $k of line $i of ${ref.file} is $d px away", d <= 3.0)
                }
            }
        }
    }

    @Test
    fun batchExpiryAndMrpAreExactOnEveryPhoto() {
        for (ref in refs) {
            val text = results.getValue(ref.file).text
            val (batch, exp, mrp) = fields(text)
            val (wantBatch, wantExp, wantMrp) = if (ref.file.startsWith("azithral")) {
                Triple("AZ5001", "12/2027", "119.50")
            } else {
                Triple("DL650A12", "04/2028", "33.60")
            }
            assertEquals("batch of ${ref.file}", wantBatch, batch)
            assertEquals("expiry of ${ref.file}", wantExp, exp)
            assertEquals("MRP of ${ref.file}", wantMrp, mrp)
        }
    }

    @Test
    fun everyRotationReadsTheSameAsTheUprightPhoto() {
        val upright = results.getValue("dolo_upright.png").lines.map { it.text }
        for (name in listOf("dolo_rot90.png", "dolo_rot180.png", "dolo_rot270.png")) {
            assertEquals(name, upright, results.getValue(name).lines.map { it.text })
        }
        assertEquals(
            results.getValue("azithral_large.png").lines.map { it.text },
            results.getValue("azithral_large_rot270.png").lines.map { it.text },
        )
    }

    @Test
    fun aSoftPhotoStillGivesTheRightBatchAndExpiry() {
        val (batch, exp, _) = fields(results.getValue("dolo_soft.jpg").text)
        assertEquals("DL650A12", batch)
        assertEquals("04/2028", exp)
    }

    @Test
    fun readingIsRepeatable() {
        val again = reader.read(TestFixtures.image("strips/dolo_soft.jpg"))
        assertEquals(results.getValue("dolo_soft.jpg").lines.map { it.text }, again.lines.map { it.text })
    }

    @Test
    fun aBlankPhotoReadsAsNothing() {
        val blank = RgbImage(600, 300, IntArray(600 * 300) { 0xFFFFFFFF.toInt() })
        val r = reader.read(blank)
        assertTrue("blank photo gave '${r.text}'", r.lines.isEmpty())
    }
}
