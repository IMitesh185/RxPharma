package com.rxpharma.ocr

/**
 * Reads the key/value metadata of an ONNX model straight from the protobuf bytes.
 *
 * onnxruntime's Java API mangles characters outside the Basic Multilingual Plane in these
 * strings (the recognition model's dictionary has one), which shifts every later label and
 * loses the final "space" class. Decoding the UTF-8 here keeps the dictionary identical to
 * the one Python's onnxruntime hands to rapidocr.
 */
internal object OnnxMetadata {
    private const val MODEL_METADATA_PROPS = 14

    fun read(model: ByteArray): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        val r = Reader(model, 0, model.size)
        while (r.more()) {
            val tag = r.varint().toInt()
            val field = tag ushr 3
            when (tag and 7) {
                0 -> r.varint()
                1 -> r.skip(8)
                5 -> r.skip(4)
                2 -> {
                    val len = r.varint().toInt()
                    if (field == MODEL_METADATA_PROPS) {
                        val entry = Reader(model, r.pos, r.pos + len)
                        var key: String? = null
                        var value: String? = null
                        while (entry.more()) {
                            val t = entry.varint().toInt()
                            if ((t and 7) != 2) {
                                entry.skipField(t and 7)
                                continue
                            }
                            val n = entry.varint().toInt()
                            val text = String(model, entry.pos, n, Charsets.UTF_8)
                            entry.skip(n)
                            when (t ushr 3) {
                                1 -> key = text
                                2 -> value = text
                            }
                        }
                        if (key != null) out[key] = value ?: ""
                    }
                    r.skip(len)
                }
                else -> throw IllegalArgumentException("not an ONNX model: wire type ${tag and 7}")
            }
        }
        return out
    }

    private class Reader(val b: ByteArray, var pos: Int, val end: Int) {
        fun more() = pos < end

        fun varint(): Long {
            var result = 0L
            var shift = 0
            while (true) {
                require(pos < end) { "truncated ONNX model" }
                val v = b[pos++].toInt()
                result = result or ((v and 0x7F).toLong() shl shift)
                if (v and 0x80 == 0) return result
                shift += 7
                require(shift < 64) { "bad varint" }
            }
        }

        fun skip(n: Int) {
            require(n >= 0 && pos + n <= end) { "truncated ONNX model" }
            pos += n
        }

        fun skipField(wire: Int) {
            when (wire) {
                0 -> varint()
                1 -> skip(8)
                5 -> skip(4)
                2 -> skip(varint().toInt())
                else -> throw IllegalArgumentException("bad wire type $wire")
            }
        }
    }
}
