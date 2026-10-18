package com.rxpharma.ocr

/**
 * rapidocr's `CTCLabelDecode`. The label list is the rec model's "character" metadata split
 * like Python's `str.splitlines()`, with a space appended and "blank" (index 0) prepended.
 * Decoding is greedy: arg-max per time step, repeated indices collapsed, blanks dropped.
 * The score is rapidocr's `np.mean(conf_list + [1e-50])`, i.e. the sum of the kept
 * probabilities divided by (kept + 1).
 */
internal class CtcDecoder(characters: List<String>) {
    val labels: Array<String> = (listOf("blank") + characters + " ").toTypedArray()

    class Decoded(val text: String, val score: Double)

    /** Decodes one sequence of [steps] x [classes] probabilities starting at [offset]. */
    fun decode(probs: FloatArray, offset: Int, steps: Int, classes: Int): Decoded {
        val sb = StringBuilder()
        var sum = 0.0
        var kept = 0
        var prev = -1
        for (t in 0 until steps) {
            val base = offset + t * classes
            var best = 0
            var bestP = probs[base]
            for (c in 1 until classes) {
                val p = probs[base + c]
                if (p > bestP) {
                    bestP = p
                    best = c
                }
            }
            val repeated = t > 0 && best == prev
            prev = best
            if (best == 0 || repeated) continue
            sb.append(if (best < labels.size) labels[best] else "")
            sum += bestP
            kept++
        }
        return Decoded(sb.toString(), (sum + 1e-50) / (kept + 1))
    }

    companion object {
        /** Python's str.splitlines(): every Unicode line boundary, no trailing empty item. */
        fun splitLines(s: String): List<String> {
            val out = ArrayList<String>()
            var start = 0
            var i = 0
            while (i < s.length) {
                val c = s[i]
                if (c == '\n' || c == '\r' || c == '\u000B' || c == '\u000C' || c == '\u001C' ||
                    c == '\u001D' || c == '\u001E' || c == '\u0085' || c == '\u2028' || c == '\u2029'
                ) {
                    out.add(s.substring(start, i))
                    if (c == '\r' && i + 1 < s.length && s[i + 1] == '\n') i++
                    start = i + 1
                }
                i++
            }
            if (start < s.length) out.add(s.substring(start))
            return out
        }
    }
}
