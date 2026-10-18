package com.rxpharma.scanner.device

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import com.rxpharma.scanner.shop.ShopServer
import org.json.JSONObject
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Which shop this phone is paired with. The device key is encrypted with a key that
 * lives in the phone's hardware-backed keystore and never leaves it; the rest (the
 * shop's addresses and certificate fingerprint) is plain app-private storage.
 */
class SecureStore(context: Context) {
    private val prefs = context.getSharedPreferences("rx.pairing", Context.MODE_PRIVATE)

    fun load(): ShopServer? {
        val meta = prefs.getString("server", null) ?: return null
        val sealed = prefs.getString("key", null) ?: return null
        val key = runCatching { open(sealed) }.getOrNull() ?: return null
        return runCatching { ShopServer.fromJson(JSONObject(meta), key) }.getOrNull()
    }

    fun save(server: ShopServer) {
        prefs.edit().putString("server", server.toJson().toString()).putString("key", seal(server.deviceKey)).apply()
    }

    /** Remember which address answered, so it is tried first next time. */
    fun rememberHost(host: String) {
        val meta = prefs.getString("server", null) ?: return
        prefs.edit().putString("server", JSONObject(meta).put("lastGoodHost", host).toString()).apply()
    }

    fun clear() {
        prefs.edit().clear().apply()
    }

    private fun secret(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build(),
        )
        return generator.generateKey()
    }

    private fun seal(plain: String): String {
        val cipher = Cipher.getInstance(TRANSFORM).apply { init(Cipher.ENCRYPT_MODE, secret()) }
        val out = cipher.iv + cipher.doFinal(plain.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(out, Base64.NO_WRAP)
    }

    private fun open(sealed: String): String {
        val bytes = Base64.decode(sealed, Base64.NO_WRAP)
        val cipher = Cipher.getInstance(TRANSFORM)
        cipher.init(Cipher.DECRYPT_MODE, secret(), GCMParameterSpec(128, bytes, 0, IV))
        return String(cipher.doFinal(bytes, IV, bytes.size - IV), Charsets.UTF_8)
    }

    private companion object {
        const val ALIAS = "rx.device.key"
        const val TRANSFORM = "AES/GCM/NoPadding"
        const val IV = 12
    }
}
