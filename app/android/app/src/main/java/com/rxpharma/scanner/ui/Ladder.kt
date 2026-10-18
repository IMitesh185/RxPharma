package com.rxpharma.scanner.ui

import com.rxpharma.scanner.shop.BatchDiff
import com.rxpharma.scanner.shop.Bill
import com.rxpharma.scanner.shop.BillLine
import com.rxpharma.scanner.shop.LineBatch
import com.rxpharma.scanner.shop.batchKey

/**
 * What to offer when a strip did not read cleanly, in the order the person should try:
 * 1 retake (the [LastScan.advice]), 2 the billed batch the read nearly is, 3 the line's
 * billed batches as buttons, 4 type it with the picture zoomed, 5 ask the shop PC to read.
 */
data class Ladder(
    /** Step 2: what the reader got, and the billed batch it nearly is (on [line]). */
    val read: String?,
    val billed: LineBatch?,
    /** The bill line these steps are about, when it is known. */
    val line: BillLine?,
    /** Step 3: the line's billed batches to pick from. */
    val pick: List<LineBatch>,
    /** Step 5 and the "read it anyway" shortcut for a photo that was judged too poor. */
    val canAskPc: Boolean,
    val canReadAnyway: Boolean,
) {
    val hasSteps: Boolean get() = billed != null || pick.isNotEmpty() || canAskPc || canReadAnyway || line != null

    companion object {
        private val NEEDS_HELP = setOf("unread", "check", "manual", "not_on_bill", "ambiguous")

        fun of(last: LastScan, bill: Bill, selectedLine: String?): Ladder {
            val p = last.proposal
            val local = last.status == "unread"
            val poor = local || (last.status == "proposed" && p != null && p.verdict in NEEDS_HELP)
            val lineId = p?.lineId?.takeIf { it.isNotBlank() } ?: selectedLine
            var line = lineId?.let { bill.line(it) }
            val readBatch = p?.batchNo?.takeIf { it.isNotBlank() } ?: BatchDiff.fromText(last.readText)

            // every (line, billed batch) the read could be, so a near-match can name its own line
            val candidates = bill.lines.filter { line == null || it.lineId == line?.lineId }
                .flatMap { l -> bill.batchesFor(l.lineId).map { l to it } }

            var billed: LineBatch? = null
            if (poor && p?.verdict != "not_on_bill" && readBatch != null) {
                val wanted = p?.nearBatch?.takeIf { it.isNotBlank() } ?: BatchDiff.closest(readBatch, candidates.map { it.second.batchNo })
                if (wanted != null && batchKey(wanted) != batchKey(readBatch)) {
                    val hits = candidates.filter { batchKey(it.second.batchNo) == batchKey(wanted) }
                    if (line == null && hits.map { it.first.lineId }.distinct().size == 1) line = hits.first().first
                    billed = hits.firstOrNull { line == null || it.first.lineId == line?.lineId }?.second
                }
            }
            val unreadBatch = local || p?.verdict == "unread" || p?.flags?.contains("batch_unread") == true
            val pick = if (line != null && poor && (unreadBatch || billed != null)) bill.batchesFor(line.lineId) else emptyList()
            return Ladder(
                read = if (billed != null) readBatch else null,
                billed = billed,
                line = if (poor) line else null,
                pick = pick,
                canAskPc = last.canAskPc && poor,
                canReadAnyway = last.canReadAnyway,
            )
        }
    }
}
