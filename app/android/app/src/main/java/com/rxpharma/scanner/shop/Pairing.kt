package com.rxpharma.scanner.shop

import org.json.JSONException
import org.json.JSONObject

/**
 * What the pairing QR on a shop PC says: where the shop server is, how to know it is
 * really the shop's (the SHA-256 of its certificate), and a one-time code.
 */
data class PairingQr(
    val server: String,
    val hosts: List<String>,
    val port: Int,
    val certSha256: String,
    val code: String,
    val kind: String,
    /** The shop PC screen this phone is bound to for good. */
    val station: String = DEFAULT_STATION,
) {
    companion object {
        const val DEFAULT_STATION = "main"
        val STATION = Regex("^[A-Za-z0-9_-]{1,40}$")
        private val HEX64 = Regex("^[0-9a-f]{64}$")
        private val CODE = Regex("^[A-Za-z0-9_-]{8,64}$")
        private val HOST = Regex("^[A-Za-z0-9.:-]{1,253}$")

        /** The pairing details, or null when this is not an RxPharma pairing code. */
        fun parse(text: String): PairingQr? = try {
            val o = JSONObject(text)
            val hosts = o.optJSONArray("hosts")?.let { a -> (0 until a.length()).map { a.getString(it) } }.orEmpty()
            val qr = PairingQr(
                server = o.optString("server"),
                hosts = hosts.filter { HOST.matches(it) },
                port = o.optInt("port"),
                certSha256 = o.optString("cert").lowercase(),
                code = o.optString("code"),
                kind = o.optString("kind", "phone"),
                station = o.optString("station", DEFAULT_STATION).ifBlank { DEFAULT_STATION },
            )
            val ok = o.optInt("rx") == 1 && qr.hosts.isNotEmpty() && qr.port in 1..65535 &&
                HEX64.matches(qr.certSha256) && CODE.matches(qr.code) && qr.kind == "phone" && STATION.matches(qr.station)
            if (ok) qr else null
        } catch (e: JSONException) {
            null
        }
    }
}

/** A shop server this phone is paired with. The device key is kept encrypted on the
 *  phone (see SecureStore); here it is in memory only. */
data class ShopServer(
    val name: String,
    val hosts: List<String>,
    val port: Int,
    val certSha256: String,
    val deviceId: String,
    val deviceKey: String,
    val deviceName: String,
    val owner: String,
    val lastGoodHost: String = "",
    /** The shop PC screen (counter / receiving) this phone is bound to; set when it paired. */
    val station: String = PairingQr.DEFAULT_STATION,
) {
    /** Hosts to try, the one that last answered first. */
    fun candidates(extra: List<String> = emptyList()): List<String> =
        (listOf(lastGoodHost) + hosts + extra).filter { it.isNotBlank() }.distinct()

    /** Everything except the device key, which is stored encrypted on its own. */
    fun toJson(): JSONObject = JSONObject()
        .put("name", name).put("hosts", hosts).put("port", port).put("cert", certSha256)
        .put("deviceId", deviceId).put("deviceName", deviceName).put("owner", owner)
        .put("lastGoodHost", lastGoodHost).put("station", station)

    companion object {
        fun fromJson(o: JSONObject, deviceKey: String): ShopServer {
            val hosts = o.optJSONArray("hosts")?.let { a -> (0 until a.length()).map { a.getString(it) } }.orEmpty()
            return ShopServer(
                name = o.optString("name"), hosts = hosts, port = o.optInt("port"), certSha256 = o.optString("cert"),
                deviceId = o.optString("deviceId"), deviceKey = deviceKey, deviceName = o.optString("deviceName"),
                owner = o.optString("owner"), lastGoodHost = o.optString("lastGoodHost"),
                station = o.optString("station").ifBlank { PairingQr.DEFAULT_STATION },
            )
        }
    }
}
