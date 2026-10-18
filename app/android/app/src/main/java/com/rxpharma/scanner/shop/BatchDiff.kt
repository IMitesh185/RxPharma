package com.rxpharma.scanner.shop

/** Comparing a batch read off a strip with the batches the bill lists. */
object BatchDiff {
    /** Edit distance between two batch numbers, letters and digits only, case ignored. */
    fun distance(a: String, b: String): Int {
        val x = batchKey(a)
        val y = batchKey(b)
        var prev = IntArray(y.length + 1) { it }
        for (i in 1..x.length) {
            val cur = IntArray(y.length + 1)
            cur[0] = i
            for (j in 1..y.length) {
                val cost = if (x[i - 1] == y[j - 1]) 0 else 1
                cur[j] = minOf(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            }
            prev = cur
        }
        return prev[y.length]
    }

    /**
     * Which characters of [read] (as typed, counting letters and digits only) are not in
     * [billed] at the same place. Used to highlight "read DL650AI2, billed DL650A12".
     */
    fun differing(read: String, billed: String): Set<Int> {
        val x = batchKey(read)
        val y = batchKey(billed)
        val d = Array(x.length + 1) { IntArray(y.length + 1) }
        for (i in 0..x.length) d[i][0] = i
        for (j in 0..y.length) d[0][j] = j
        for (i in 1..x.length) for (j in 1..y.length) {
            d[i][j] = minOf(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + if (x[i - 1] == y[j - 1]) 0 else 1)
        }
        val bad = HashSet<Int>()
        var i = x.length
        var j = y.length
        while (i > 0 || j > 0) {
            when {
                i > 0 && j > 0 && d[i][j] == d[i - 1][j - 1] + (if (x[i - 1] == y[j - 1]) 0 else 1) -> {
                    if (x[i - 1] != y[j - 1]) bad += i - 1
                    i--; j--
                }
                i > 0 && d[i][j] == d[i - 1][j] + 1 -> { bad += i - 1; i-- }
                else -> j--
            }
        }
        return bad
    }

    /**
     * The one billed batch a partial or smudged read points to: at most two characters
     * wrong, or six or more characters of it read in a row. Null when nothing, or more
     * than one batch, fits - a person must choose then.
     */
    fun closest(read: String, billed: Collection<String>): String? {
        val key = batchKey(read)
        if (key.length < 3) return null
        val scored = billed.filter { batchKey(it).isNotEmpty() }.distinctBy { batchKey(it) }.mapNotNull { b ->
            val k = batchKey(b)
            val d = distance(key, k)
            val contiguous = key.length >= 6 && (k.contains(key) || key.contains(k))
            when {
                k == key -> b to 0
                d <= 2 && key.length >= 5 -> b to d
                contiguous -> b to 3
                else -> null
            }
        }
        val best = scored.minOfOrNull { it.second } ?: return null
        return scored.filter { it.second == best }.singleOrNull()?.first
    }

    /** The batch number in the text the reader returned, or null. */
    fun fromText(text: String): String? {
        val flat = text.lines().map { it.trim() }
        for (line in flat) {
            val m = Regex("^\\d?\\s*(?:B\\.?\\s*NO\\.?|BATCH(?:\\s*NO\\.?)?)\\s*[:.\\-]?\\s*([A-Z0-9][A-Z0-9\\-/]{2,})", RegexOption.IGNORE_CASE).find(line)
            if (m != null) return m.groupValues[1].uppercase()
        }
        return null
    }
}
