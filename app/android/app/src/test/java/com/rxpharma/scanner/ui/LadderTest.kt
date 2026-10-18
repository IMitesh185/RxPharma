package com.rxpharma.scanner.ui

import com.rxpharma.scanner.shop.Bill
import com.rxpharma.scanner.shop.BillLine
import com.rxpharma.scanner.shop.Count
import com.rxpharma.scanner.shop.Proposal
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LadderTest {
    private fun line(id: String, med: String, batch: String, exp: String = "2028-04-30") =
        BillLine(id, "m-$id", med, 10, batch, exp, 3360, false, 0, 1, emptyList())

    private val bill = Bill(
        "r1", "INV-1", "Distributor", "open", 1,
        lines = listOf(line("L1", "DOLO-650", "DL650A12"), line("L2", "AZITHRAL 500", "AZ5001", "2027-12-31")),
        scans = emptyList(), counts = emptyList<Count>(), recount = emptySet(),
    )

    private fun proposal(verdict: String, line: String = "", batch: String = "", flags: List<String> = emptyList(), near: String = "") =
        Proposal(verdict, "", line, "DOLO-650", batch, "04/28", 0, flags, emptyList(), null, near)

    private fun last(status: String, p: Proposal? = null, text: String = "", askPc: Boolean = false, anyway: Boolean = false) =
        LastScan("s1", "r1", status, p, "", readText = text, canAskPc = askPc, canReadAnyway = anyway)

    @Test
    fun aMisreadBatchNamesTheBilledOneAndItsLine() {
        val l = Ladder.of(last("proposed", proposal("check", "L1", "DL650AI2", listOf("batch_differs"))), bill, null)
        assertEquals("DL650AI2", l.read)
        assertEquals("DL650A12", l.billed?.batchNo)
        assertEquals("L1", l.line?.lineId)
    }

    @Test
    fun theServersNearBatchIsUsedWhenItGivesOne() {
        val l = Ladder.of(last("proposed", proposal("check", "L1", "DL650AI2", listOf("batch_differs"), near = "DL650A12")), bill, null)
        assertEquals("DL650A12", l.billed?.batchNo)
    }

    @Test
    fun aPartialBatchWithNoLineFindsTheLineByItsBatch() {
        val l = Ladder.of(last("proposed", proposal("unread", "", "AZ500", emptyList())), bill, null)
        assertEquals("AZ5001", l.billed?.batchNo)
        assertEquals("L2", l.line?.lineId)
    }

    @Test
    fun anUnreadPhotoOffersTheSelectedLinesBatchesAndThePc() {
        val l = Ladder.of(last("unread", askPc = true), bill, "L1")
        assertNull(l.billed)
        assertEquals(listOf("DL650A12"), l.pick.map { it.batchNo })
        assertTrue(l.canAskPc)
        assertEquals("L1", l.line?.lineId)
    }

    @Test
    fun withoutALineThereAreNoButtonsToPick() {
        val l = Ladder.of(last("unread", text = "garbage"), bill, null)
        assertTrue(l.pick.isEmpty())
        assertNull(l.line)
    }

    @Test
    fun aCleanMatchOffersNothing() {
        val l = Ladder.of(last("proposed", proposal("match", "L1", "DL650A12")), bill, null)
        assertFalse(l.hasSteps)
    }

    @Test
    fun aMedicineNotOnTheBillIsNotMatchedToABatch() {
        val l = Ladder.of(last("proposed", proposal("not_on_bill", "", "DL650AI2")), bill, null)
        assertNull(l.billed)
    }

    @Test
    fun aPoorPhotoCanBeReadAnyway() {
        val l = Ladder.of(last("unread", anyway = true), bill, null)
        assertTrue(l.canReadAnyway)
        assertTrue(l.hasSteps)
    }

    @Test
    fun theBatchIsFoundInTheRawTextWhenTheServerReadNone() {
        val l = Ladder.of(last("proposed", proposal("check", "L1", "", listOf("batch_unread")), text = "DOLO-650\nB.No. DL650AI2"), bill, null)
        assertEquals("DL650A12", l.billed?.batchNo)
        assertEquals(listOf("DL650A12"), l.pick.map { it.batchNo })
    }
}
