package com.rxpharma.ocr

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class CtcDecoderTest {
    // labels: 0 blank, 1 "A", 2 "B", 3 "C", 4 " "
    private val decoder = CtcDecoder(listOf("A", "B", "C"))

    private fun probs(vararg best: Int): FloatArray {
        val classes = 5
        val out = FloatArray(best.size * classes) { 0.01f }
        for ((t, b) in best.withIndex()) out[t * classes + b] = 0.9f
        return out
    }

    @Test
    fun repeatedClassesCollapseAndBlanksSeparate() {
        val d = decoder.decode(probs(1, 1, 0, 1, 2, 2, 3), 0, 7, 5)
        assertEquals("AABC", d.text)
    }

    @Test
    fun scoreIsTheKeptMeanOverKeptPlusOne() {
        val d = decoder.decode(probs(1, 0, 2), 0, 3, 5)
        assertEquals("AB", d.text)
        assertEquals(1.8 / 3.0, d.score, 1e-6)
    }

    @Test
    fun anAllBlankSequenceIsEmpty() {
        val d = decoder.decode(probs(0, 0, 0), 0, 3, 5)
        assertEquals("", d.text)
        assertTrue(d.score < 1e-6)
    }

    @Test
    fun decodesFromAnOffsetInABatch() {
        val batch = probs(3, 3, 3) + probs(2, 0, 1)
        assertEquals("C", decoder.decode(batch, 0, 3, 5).text)
        assertEquals("BA", decoder.decode(batch, 15, 3, 5).text)
    }

    @Test
    fun splitLinesFollowsPython() {
        assertEquals(listOf("a", "b", "c"), CtcDecoder.splitLines("a\nb\r\nc\n"))
        assertEquals(listOf("a", "", "b"), CtcDecoder.splitLines("a\n\nb"))
        assertEquals(emptyList<String>(), CtcDecoder.splitLines(""))
    }
}
