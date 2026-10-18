package com.rxpharma.scanner.shop

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class BatchDiffTest {
    @Test
    fun distanceCountsEditsOnLettersAndDigitsOnly() {
        assertEquals(0, BatchDiff.distance("DL650A12", "dl-650 a12"))
        assertEquals(1, BatchDiff.distance("DL650AI2", "DL650A12"))
        assertEquals(2, BatchDiff.distance("DL65A12", "DL650A1X"))
    }

    @Test
    fun differingMarksTheMisreadCharacter() {
        assertEquals(setOf(6), BatchDiff.differing("DL650AI2", "DL650A12"))
        assertEquals(emptySet<Int>(), BatchDiff.differing("DL650A12", "DL650A12"))
    }

    @Test
    fun closestAcceptsOneOrTwoWrongCharacters() {
        assertEquals("DL650A12", BatchDiff.closest("DL650AI2", listOf("AZ5001", "DL650A12")))
        assertEquals("DL650A12", BatchDiff.closest("DL6S0AI2", listOf("DL650A12")))
    }

    @Test
    fun closestAcceptsASixCharacterRunOfTheBatch() {
        assertEquals("DL650A12", BatchDiff.closest("DL650A", listOf("DL650A12", "AZ5001")))
        assertEquals("DL650A12", BatchDiff.closest("650A12", listOf("DL650A12", "AZ5001")))
    }

    @Test
    fun closestRefusesWhenNothingOrTwoBatchesFit() {
        assertNull(BatchDiff.closest("XYZ999", listOf("DL650A12", "AZ5001")))
        assertNull(BatchDiff.closest("DL650A1", listOf("DL650A12", "DL650A13")))
        assertNull(BatchDiff.closest("DL", listOf("DL650A12")))
    }

    @Test
    fun fromTextFindsTheBatchLine() {
        assertEquals("DL650A12", BatchDiff.fromText("DOLO-650\nB.No. DL650A12\nEXP. 04/2028"))
        assertEquals("DL650A12", BatchDiff.fromText("DOLO-650\nB.No.DL650A12\nEXP.04/2028"))
        assertEquals("AZ5001", BatchDiff.fromText("Batch No: AZ5001"))
        assertNull(BatchDiff.fromText("DOLO-650\nEXP. 04/2028"))
    }
}
