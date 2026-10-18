package com.rxpharma.scanner

import android.app.Application
import com.rxpharma.scanner.device.SecureStore
import com.rxpharma.scanner.device.ShopDiscovery
import com.rxpharma.scanner.shop.Outbox
import com.rxpharma.scanner.shop.OutboxSender
import com.rxpharma.scanner.shop.SendResult
import com.rxpharma.scanner.shop.ShopApi
import com.rxpharma.scanner.shop.ShopError
import com.rxpharma.scanner.shop.ShopServer
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import java.io.File

/** The app's long-lived parts: pairing, the shop API and the prescription outbox. */
class ScannerApp : Application() {
    lateinit var store: SecureStore
    lateinit var discovery: ShopDiscovery
    lateinit var outbox: Outbox
    lateinit var api: ShopApi
    lateinit var sender: PrescriptionSender
    val server = MutableStateFlow<ShopServer?>(null)
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    override fun onCreate() {
        super.onCreate()
        store = SecureStore(this)
        server.value = store.load()
        discovery = ShopDiscovery(this)
        outbox = Outbox(File(filesDir, "outbox"))
        api = ShopApi(
            server = { server.value },
            deviceApi = BuildConfig.DEVICE_API,
            onGoodHost = { host ->
                server.value = server.value?.copy(lastGoodHost = host)
                store.rememberHost(host)
            },
            discovered = { discovery.recent() },
        )
        sender = PrescriptionSender(outbox, api, discovery, server, scope, onQueued = { SendWorker.schedule(this) })
        if (outbox.count() > 0) SendWorker.schedule(this)       // photos left from before the app was stopped
    }

    fun paired(server: ShopServer) {
        store.save(server)
        this.server.value = server
        sender.wake()
    }

    fun unpair() {
        store.clear()
        server.value = null
    }
}

/**
 * Delivers queued prescription photos in the background, oldest first: at once when one is
 * added, otherwise with growing waits while the shop PC is out of reach - and looks
 * for the PC by name when its address may have changed.
 */
class PrescriptionSender(
    private val outbox: Outbox,
    private val api: ShopApi,
    private val discovery: ShopDiscovery,
    private val server: MutableStateFlow<ShopServer?>,
    scope: CoroutineScope,
    private val onQueued: () -> Unit = {},
) {
    val results = MutableSharedFlow<SendResult>(extraBufferCapacity = 64)
    val waiting = MutableStateFlow(outbox.count())
    val problem = MutableStateFlow<ShopError?>(null)
    private val wakeUp = Channel<Unit>(Channel.CONFLATED)
    private var lastSearch = 0L

    fun refresh() {
        waiting.value = outbox.count()
    }

    fun wake() {
        refresh()
        if (waiting.value > 0) onQueued()     // a background job too, in case Android stops the app before it is sent
        wakeUp.trySend(Unit)
    }

    init {
        scope.launch(Dispatchers.IO) {
            var pause = 2_000L
            while (true) {
                if (server.value != null && outbox.count() > 0) {
                    val error = OutboxSender(outbox, api).sendAll { results.tryEmit(it) }
                    waiting.value = outbox.count()
                    problem.value = error
                    if (error == null) {
                        pause = 2_000L
                    } else {
                        if (error.kind == ShopError.Kind.UNREACHABLE || error.kind == ShopError.Kind.NOT_THE_SHOP) search()
                        pause = minOf(pause * 2, 30_000L)
                    }
                    withTimeoutOrNull(if (error == null) 30_000L else pause) { wakeUp.receive() }
                } else {
                    waiting.value = outbox.count()
                    withTimeoutOrNull(30_000L) { wakeUp.receive() }
                }
            }
        }
    }

    private fun search() {
        val s = server.value ?: return
        val now = System.currentTimeMillis()
        if (now - lastSearch < 60_000) return
        lastSearch = now
        discovery.search(s.certSha256)
    }
}
