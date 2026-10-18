package com.rxpharma.scanner.shop

import okhttp3.OkHttpClient
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

/**
 * Trusts exactly one certificate: the shop server's, whose SHA-256 came in the pairing
 * QR scanned off the shop PC's screen. No certificate authority is involved (a shop
 * has no internet), and whatever address answers, anything presenting a different
 * certificate is refused.
 */
class PinnedTrustManager(pinSha256Hex: String) : X509TrustManager {
    private val pin = pinSha256Hex.lowercase().toByteArray()

    override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
        val leaf = chain?.firstOrNull() ?: throw CertificateException("no certificate")
        val seen = sha256Hex(leaf.encoded).toByteArray()
        if (!MessageDigest.isEqual(seen, pin)) throw NotTheShopException()
    }

    override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) =
        throw CertificateException("this phone does not accept connections")

    override fun getAcceptedIssuers(): Array<X509Certificate> = arrayOf()
}

/** The server answered with a certificate that is not the shop's. */
class NotTheShopException : CertificateException("this is not the shop's server")

fun sha256Hex(bytes: ByteArray): String =
    MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

/** An HTTP client that only talks to the server holding the pinned certificate. */
fun pinnedClient(pinSha256Hex: String, base: OkHttpClient = OkHttpClient()): OkHttpClient {
    val trust = PinnedTrustManager(pinSha256Hex)
    val tls = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), null) }
    return base.newBuilder()
        .sslSocketFactory(tls.socketFactory, trust)
        .hostnameVerifier { _, _ -> true }           // the pin is the identity; addresses change
        .connectTimeout(3, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .writeTimeout(30, TimeUnit.SECONDS)
        .build()
}
