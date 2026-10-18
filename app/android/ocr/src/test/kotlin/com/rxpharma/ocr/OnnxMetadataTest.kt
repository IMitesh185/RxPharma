package com.rxpharma.ocr

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.io.ByteArrayOutputStream

class OnnxMetadataTest {
    private fun varint(out: ByteArrayOutputStream, value: Int) {
        var v = value
        while (v >= 0x80) {
            out.write((v and 0x7F) or 0x80)
            v = v ushr 7
        }
        out.write(v)
    }

    private fun field(out: ByteArrayOutputStream, number: Int, payload: ByteArray) {
        varint(out, (number shl 3) or 2)
        varint(out, payload.size)
        out.write(payload)
    }

    private fun entry(key: String, value: String): ByteArray {
        val o = ByteArrayOutputStream()
        field(o, 1, key.toByteArray(Charsets.UTF_8))
        field(o, 2, value.toByteArray(Charsets.UTF_8))
        return o.toByteArray()
    }

    @Test
    fun readsKeysAndValuesAroundOtherFields() {
        val m = ByteArrayOutputStream()
        varint(m, (1 shl 3) or 0); varint(m, 8) // ir_version
        field(m, 7, ByteArray(300) { 7 }) // graph
        field(m, 14, entry("character", "a\nb\n\uD84C\uDDC9"))
        field(m, 14, entry("other", "x"))
        val md = OnnxMetadata.read(m.toByteArray())
        assertEquals("a\nb\n\uD84C\uDDC9", md["character"])
        assertEquals("x", md["other"])
        assertNull(md["missing"])
    }

    @Test
    fun theRecognitionDictionaryMatchesPythonsLabelCount() {
        val dictionary = OnnxMetadata.read(TestFixtures.model("ch_PP-OCRv3_rec_infer.onnx"))["character"]!!
        val labels = CtcDecoder(CtcDecoder.splitLines(dictionary)).labels
        // 6623 characters in the file, plus the CTC blank in front and the space class at the end
        assertEquals(6625, labels.size)
        assertEquals("blank", labels.first())
        assertEquals(" ", labels.last())
    }
}
