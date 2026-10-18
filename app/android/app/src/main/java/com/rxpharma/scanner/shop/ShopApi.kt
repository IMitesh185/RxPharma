package com.rxpharma.scanner.shop

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.sse.EventSource
import okhttp3.sse.EventSourceListener
import okhttp3.sse.EventSources
import org.json.JSONArray
import org.json.JSONObject
import org.json.JSONTokener
import java.io.IOException
import java.net.URLEncoder
import java.util.Base64
import java.util.UUID
import java.util.concurrent.TimeUnit

/** Why talking to the shop server did not work, in terms the screen can explain. */
class ShopError(val kind: Kind, message: String, val code: String = "", val details: JSONObject? = null, val status: Int = 0) : Exception(message) {
    enum class Kind { UNREACHABLE, NOT_THE_SHOP, UNPAIRED, NOT_ALLOWED, REJECTED, BUSY, UPDATE_NEEDED, FAILED }

    /** 409 STATION_IDLE: the shop PC's screen is neither at the counter nor receiving. */
    val isStationIdle: Boolean get() = code == "STATION_IDLE"

    /** 422 MAT_MARKERS: the mat's corner markers were not all visible in the photo. */
    val isMatMarkers: Boolean get() = code == "MAT_MARKERS"

    /** The marker ids the server did find (MAT_MARKERS). */
    val foundMarkers: List<Int> get() = details?.optJSONArray("found")?.let { a -> (0 until a.length()).map { a.optInt(it) } }.orEmpty()
}

private val JSON = "application/json".toMediaType()
private val JPEG = "image/jpeg".toMediaType()

/**
 * The shop server, over HTTPS pinned to its certificate. Every call carries this
 * phone's device key; the server decides who did what from it. Addresses are tried
 * in order (the one that answered last first, then the paired ones, then any found
 * by name on the network); an address answering with another certificate is skipped.
 *
 * Calls block: use them from a background dispatcher. Commands and scans are safe to
 * repeat - the server ignores a correlation or scan id it has already seen.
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

    /** The `data` of a query. */
    fun query(name: String, params: JSONObject = JSONObject()): Any? {
        val answer = post("/query", JSONObject().put("name", name).put("params", params)) as JSONObject
        return answer.opt("data").takeUnless { it == JSONObject.NULL }
    }

    /** The `result` of a command. Repeating it with the same correlation does nothing more. */
    fun command(name: String, payload: JSONObject, correlation: String = UUID.randomUUID().toString()): JSONObject {
        val answer = post("/command", JSONObject().put("name", name).put("payload", payload).put("correlation", correlation))
        return (answer as JSONObject).optJSONObject("result") ?: JSONObject()
    }

    fun post(path: String, body: JSONObject): Any = call { base ->
        authorized(Request.Builder().url(base + path)).post(body.toString().toRequestBody(JSON)).build()
    }

    fun get(path: String): Any = call { base -> authorized(Request.Builder().url(base + path)).get().build() }

    // ---- station (counter / receiving mat) -------------------------------------

    /** What the shop PC screen this phone is bound to is doing now. */
    fun currentStation(): StationState = Parse.station(get("/station/current") as JSONObject)

    /**
     * One scan for whatever the station is doing. Safe to repeat: the same [scanId] returns the
     * stored answer. 409 STATION_IDLE (see [ShopError.isStationIdle]) when the PC is idle.
     */
    fun postScan(scanId: String, text: String? = null, photo: ByteArray? = null, takenAt: String? = null, meta: JSONObject? = null): StationScanAnswer {
        val body = JSONObject().put("scanId", scanId)
        text?.let { body.put("text", it) }
        photo?.let { body.put("photo", Base64.getEncoder().encodeToString(it)) }
        takenAt?.let { body.put("takenAt", it) }
        meta?.let { body.put("meta", it) }
        return Parse.stationAnswer(post("/station/scan", body) as JSONObject)
    }

    /**
     * A photo of the whole mat (raw JPEG). [only] re-reads just those slots (a rescan of the same
     * [matId]). 422 MAT_MARKERS (see [ShopError.isMatMarkers]) when the corner markers are not visible.
     */
    fun postMat(matId: String, layout: String, jpeg: ByteArray, only: List<Int> = emptyList(), wait: Boolean = false, meta: JSONObject? = null): MatAccepted {
        val query = buildString {
            append("?matId=").append(URLEncoder.encode(matId, "UTF-8"))
            append("&layout=").append(URLEncoder.encode(layout, "UTF-8"))
            if (only.isNotEmpty()) append("&only=").append(only.joinToString(","))
            append("&wait=").append(if (wait) 1 else 0)
        }
        val answer = call { base ->
            val builder = authorized(Request.Builder().url("$base/station/scan-mat$query"))
            meta?.let { builder.header("X-Capture-Meta", encodeMeta(it)) }
            builder.post(jpeg.toRequestBody(JPEG)).build()
        }
        return Parse.matAccepted(answer as JSONObject)
    }

    /** How the reading of a mat is going, slot by slot. */
    fun mat(matId: String): MatStatus =
        Parse.matStatus(get("/station/mat/" + URLEncoder.encode(matId, "UTF-8").replace("+", "%20")) as JSONObject)

    /** Live change notices for some topics (e.g. "receipt:<id>"). Close it to stop. */
    fun events(topics: List<String>, after: Long?, listener: EventSourceListener): EventSource {
        val s = server() ?: throw ShopError(ShopError.Kind.UNPAIRED, "This phone is not paired with a shop.")
        val host = s.candidates(discovered()).first()
        val url = buildString {
            append("${base(host, s.port)}/events?topics=").append(topics.joinToString(","))
            if (after != null) append("&after=").append(after)
        }
        val client = client(s.certSha256).newBuilder().readTimeout(60, TimeUnit.SECONDS).build()
        return EventSources.createFactory(client).newEventSource(authorized(Request.Builder().url(url)).build(), listener)
    }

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

        /** The X-Capture-Meta header value: the meta JSON, URL-encoded (spaces as %20). */
        fun encodeMeta(meta: JSONObject): String = URLEncoder.encode(meta.toString(), "UTF-8").replace("+", "%20")

        fun causedByImpostor(e: Throwable): Boolean {
            var t: Throwable? = e
            while (t != null) {
                if (t is NotTheShopException) return true
                t = t.cause
            }
            return false
        }

        /** Live notices arrive as JSON arrays of changes; the screen only needs to know
         *  something on its topic changed (or that it must reload everything). */
        fun listener(onChange: (reset: Boolean, lastSeq: Long?) -> Unit, onFailure: (Throwable?) -> Unit): EventSourceListener =
            object : EventSourceListener() {
                override fun onEvent(eventSource: EventSource, id: String?, type: String?, data: String) {
                    when (type) {
                        "changes" -> onChange(false, id?.toLongOrNull())
                        "reset" -> onChange(true, id?.toLongOrNull())
                    }
                }

                override fun onFailure(eventSource: EventSource, t: Throwable?, response: Response?) = onFailure(t)
                override fun onClosed(eventSource: EventSource) = onFailure(null)
            }

        fun array(value: Any?): JSONArray = value as? JSONArray ?: JSONArray()
    }
}
