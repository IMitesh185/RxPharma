package com.rxpharma.scanner.device

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.net.wifi.WifiManager
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Finds the shop server by name on the shop Wi-Fi when its address has changed. The
 * server announces `_rxpharma._tcp` with the start of its certificate fingerprint;
 * only servers whose announcement matches this phone's pin are returned. Trust still
 * comes from the full pin when connecting.
 */
class ShopDiscovery(private val context: Context) {
    private val found = ConcurrentHashMap<String, Long>()

    /** Addresses found recently (the API tries them after the paired ones). */
    fun recent(): List<String> {
        val now = System.currentTimeMillis()
        return found.filterValues { now - it < 10 * 60_000 }.keys.toList()
    }

    /** Look for the shop server for up to [timeoutMs]; blocking, call off the main thread. */
    fun search(certSha256: String, timeoutMs: Long = 4000): List<String> {
        val nsd = context.getSystemService(NsdManager::class.java) ?: return emptyList()
        val wifi = context.applicationContext.getSystemService(WifiManager::class.java)
        val lock = wifi?.createMulticastLock("rx.discovery")?.apply { setReferenceCounted(false); acquire() }
        val done = CountDownLatch(1)
        val prefix = certSha256.take(16)
        val results = mutableListOf<String>()
        val listener = object : NsdManager.DiscoveryListener {
            override fun onDiscoveryStarted(serviceType: String) = Unit
            override fun onDiscoveryStopped(serviceType: String) = Unit
            override fun onStartDiscoveryFailed(serviceType: String, errorCode: Int) = done.countDown()
            override fun onStopDiscoveryFailed(serviceType: String, errorCode: Int) = Unit
            override fun onServiceLost(serviceInfo: NsdServiceInfo) = Unit
            override fun onServiceFound(serviceInfo: NsdServiceInfo) {
                @Suppress("DEPRECATION")
                nsd.resolveService(serviceInfo, object : NsdManager.ResolveListener {
                    override fun onResolveFailed(serviceInfo: NsdServiceInfo, errorCode: Int) = Unit
                    override fun onServiceResolved(info: NsdServiceInfo) {
                        val cert = info.attributes["cert"]?.toString(Charsets.UTF_8).orEmpty()
                        @Suppress("DEPRECATION")
                        val host = info.host?.hostAddress
                        if (host != null && cert == prefix) {
                            synchronized(results) { results += host }
                            found[host] = System.currentTimeMillis()
                            done.countDown()
                        }
                    }
                })
            }
        }
        try {
            nsd.discoverServices(SERVICE, NsdManager.PROTOCOL_DNS_SD, listener)
            done.await(timeoutMs, TimeUnit.MILLISECONDS)
        } catch (e: Exception) {
            // discovery is a convenience: the saved addresses and the QR still work
        } finally {
            runCatching { nsd.stopServiceDiscovery(listener) }
            runCatching { lock?.release() }
        }
        return synchronized(results) { results.toList() }
    }

    companion object {
        const val SERVICE = "_rxpharma._tcp"
    }
}
