package com.rxpharma.scanner.shop

import org.json.JSONArray
import org.json.JSONObject

/** What the shop PC screen this phone is bound to is doing. */
enum class StationMode(val wire: String) {
    IDLE("idle"), COUNTER("counter"), RECEIVING("receiving");

    companion object {
        fun of(wire: String?): StationMode = entries.firstOrNull { it.wire == wire } ?: IDLE
    }
}

data class StationState(
    val station: String, val name: String, val mode: StationMode, val saleId: String, val receiptId: String,
    val active: Boolean, val updatedAt: String, val phones: Int,
) {
    /** A station that has not been heard from (active = false) is idle whatever it last said. */
    val effectiveMode: StationMode get() = if (active) mode else StationMode.IDLE

    /** The sale the PC screen is on. Only set when the PC is at the counter. */
    val currentSaleId: String get() = if (effectiveMode == StationMode.COUNTER) saleId.trim() else ""

    /** Short words for the banner. */
    fun label(): String = when (effectiveMode) {
        StationMode.COUNTER -> "Counter" + name.takeIf { it.isNotBlank() }?.let { " · $it" }.orEmpty()
        StationMode.RECEIVING -> "Receiving bill" + name.takeIf { it.isNotBlank() }?.let { " · $it" }.orEmpty()
        StationMode.IDLE -> "Idle"
    }
}

object Parse {
    fun station(o: JSONObject): StationState = StationState(
        station = o.optString("station"), name = o.optString("name"), mode = StationMode.of(o.optString("mode")),
        saleId = o.optString("saleId"), receiptId = o.optString("receiptId"), active = o.optBoolean("active"),
        updatedAt = o.optString("updatedAt"), phones = o.optInt("phones"),
    )

    fun prescriptionAnswer(o: JSONObject): PrescriptionAnswer = PrescriptionAnswer(
        prescriptionId = o.optString("prescriptionId"), billNo = o.optString("billNo"), replayed = o.optBoolean("replayed"),
    )

    fun heardAnswer(o: JSONObject): HeardAnswer = HeardAnswer(state = o.optString("state"))

    fun array(value: Any?): JSONArray = value as? JSONArray ?: JSONArray()
}
