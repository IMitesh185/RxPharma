package com.rxpharma.scanner.shop

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import org.json.JSONObject
import org.json.JSONTokener
import java.io.IOException

/** Why talking to the shop server did not work, in terms the screen can explain. */
class ShopError(val kind: Kind, message: String, val code: String = "", val details: JSONObject? = null, val status: Int = 0) : Exception(message) {
    enum class Kind { UNREACHABLE, NOT_THE_SHOP, UNPAIRED, NOT_ALLOWED, REJECTED, BUSY, UPDATE_NEEDED, FAILED }

    /** The server looked at this and said no (no bill named, a bad photo, not allowed): sending it again will not help. */
    val neverAccepted: Boolean get() = kind == Kind.REJECTED || kind == Kind.NOT_ALLOWED || status == 400
}

private val JSON = "application/json".toMediaType()

/**
 * The shop server, over HTTPS pinned to its certificate. Every call carries this
 * phone's device key; the server decides who did what from it. Addresses are tried
 * in order (the one that answered last first, then the paired ones, then any found
 * by name on the network); an address answering with another certificate is skipped.
 *
 * Calls block: use them from a background dispatcher. A prescription photo is safe to
 * repeat - the server ignores an id it has already seen.
 */
class ShopApi(
    private val server: () -> ShopServer?,
    private val deviceApi: Int,
    private val onGoodHost: (String) -> Unit = {},
    private val discovered: () -> List<String> = { emptyList() },
    private val clientFor: (String) -> OkHttpClient = { pin -> pinnedClient(pin) },
) {
    @Volatile private var cached: Pair<String, OkHttpClient>? = null

    private fun client(pin: String): OkHttpClient =
        cached?.takeIf { it.first == pin }?.second ?: clientFor(pin).also { cached = pin to it }

    // ---- pairing -------------------------------------------------------------

    /** Trade the one-time code for this phone's device key. */
    fun pair(qr: PairingQr, deviceName: String, owner: String): ShopServer {
        val body = JSONObject().put("code", qr.code).put("name", deviceName).put("owner", owner)
        val client = client(qr.certSha256)
        val (host, answer) = firstAnswering(qr.hosts, qr.port, client) { base ->
            Request.Builder().url("$base/pair").header("X-RxPharma-Device-Api", deviceApi.toString())
                .post(body.toString().toRequestBody(JSON)).build()
        }
        val o = answer as JSONObject
        return ShopServer(
            name = o.optString("server", qr.server), hosts = qr.hosts, port = qr.port, certSha256 = qr.certSha256,
            deviceId = o.getString("deviceId"), deviceKey = o.getString("key"), deviceName = o.optString("name", deviceName),
            owner = o.optString("owner", owner), lastGoodHost = host,
            station = o.optString("station").ifBlank { qr.station },
        )
    }

    // ---- calls ---------------------------------------------------------------

    fun health(): JSONObject = get("/health") as JSONObject

    fun me(): JSONObject = get("/me") as JSONObject

    fun post(path: String, body: JSONObject): Any = call { base ->
        authorized(Request.Builder().url(base + path)).post(body.toString().toRequestBody(JSON)).build()
    }

    fun get(path: String): Any = call { base -> authorized(Request.Builder().url(base + path)).get().build() }

    // ---- station and prescriptions ---------------------------------------------

    /** What the shop PC screen this phone is bound to is doing now. */
    fun currentStation(): StationState = Parse.station(get("/station/current") as JSONObject)

    /**
     * One prescription photo, attached to a bill. Safe to repeat: the same prescriptionId is the
     * same photo, and the server answers a repeat with `replayed`.
     */
    fun postPrescription(item: QueuedPrescription): PrescriptionAnswer =
        Parse.prescriptionAnswer(post("/prescriptions", item.body()) as JSONObject)

    // ---- voice ---------------------------------------------------------------

    /**
     * Words this phone heard, for the shop PC's counter to show and the pharmacist to confirm. Sent live, never
     * queued: words that reach the counter minutes later would be acted on at the wrong moment. Safe to repeat -
     * the shop PC answers "duplicate" for an utterance id it already has.
     */
    fun sendHeard(heard: Heard): HeardAnswer = Parse.heardAnswer(post("/voice/heard", heard.body()) as JSONObject)

    // ---- plumbing ------------------------------------------------------------

    private fun authorized(builder: Request.Builder): Request.Builder {
        val s = server() ?: throw ShopError(ShopError.Kind.UNPAIRED, "This phone is not paired with a shop.")
        return builder.header("Authorization", "Device ${s.deviceKey}")
            .header("X-RxPharma-Device-Api", deviceApi.toString())
    }

    private fun call(build: (String) -> Request): Any {
        val s = server() ?: throw ShopError(ShopError.Kind.UNPAIRED, "This phone is not paired with a shop.")
        val (host, answer) = firstAnswering(s.candidates(discovered()), s.port, client(s.certSha256), build)
        if (host != s.lastGoodHost) onGoodHost(host)
        return answer
    }

    private fun firstAnswering(hosts: List<String>, port: Int, client: OkHttpClient, build: (String) -> Request): Pair<String, Any> {
        var sawImpostor = false
        for (host in hosts) {
            try {
                client.newCall(build(base(host, port))).execute().use { response -> return host to parse(response) }
            } catch (e: IOException) {
                if (causedByImpostor(e)) sawImpostor = true    // another device has this address now
            }
        }
        throw if (sawImpostor) {
            ShopError(ShopError.Kind.NOT_THE_SHOP, "The shop PC was not found at its usual address. Scan the pairing code on the PC again.")
        } else {
            ShopError(ShopError.Kind.UNREACHABLE, "Can't reach the shop PC. Check this phone is on the shop Wi-Fi and RxPharma is open on the PC.")
        }
    }

    private fun parse(response: Response): Any {
        val text = response.body.string()
        val parsed = if (text.isBlank()) JSONObject() else runCatching { JSONTokener(text).nextValue() }.getOrNull() ?: JSONObject()
        if (response.isSuccessful) return parsed
        val o = parsed as? JSONObject
        val message = o?.optString("message")?.takeIf { it.isNotBlank() }
            ?: o?.optString("reason")?.takeIf { it.isNotBlank() } ?: "The shop PC answered ${response.code}."
        val code = o?.optString("code").orEmpty()
        throw when (response.code) {
            401 -> ShopError(ShopError.Kind.UNPAIRED, "This phone is no longer paired with the shop. Pair it again.", code, o, 401)
            403 -> ShopError(ShopError.Kind.NOT_ALLOWED, message, code, o, 403)
            422 -> ShopError(ShopError.Kind.REJECTED, message, code, o, 422)
            426 -> ShopError(ShopError.Kind.UPDATE_NEEDED, message, code, o, 426)
            429, 503 -> ShopError(ShopError.Kind.BUSY, message, code, o, response.code)
            else -> ShopError(ShopError.Kind.FAILED, message, code, o, response.code)
        }
    }

    companion object {
        fun base(host: String, port: Int): String = if (':' in host) "https://[$host]:$port" else "https://$host:$port"

        fun causedByImpostor(e: Throwable): Boolean {
            var t: Throwable? = e
            while (t != null) {
                if (t is NotTheShopException) return true
                t = t.cause
            }
            return false
        }
    }
}
