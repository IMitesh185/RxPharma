package com.rxpharma.scanner

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color
import com.rxpharma.scanner.ui.MainScreen
import com.rxpharma.scanner.ui.MainViewModel

class MainActivity : ComponentActivity() {
    private val vm: MainViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        handleTestLink(intent)
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(primary = Color(0xFF1F5FBF))) { MainScreen(vm) }
        }
    }

    override fun onStart() {
        super.onStart()
        vm.setForeground(true)
    }

    override fun onStop() {
        vm.setForeground(false)
        super.onStop()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleTestLink(intent)
    }

    /**
     * Debug builds only (the link is declared in src/debug): pair from a QR's text,
     * to drive the app from a PC for testing without pointing the camera at anything.
     */
    private fun handleTestLink(intent: Intent?) {
        if (!BuildConfig.DEBUG) return
        val uri = intent?.data ?: return
        if (uri.scheme != "rxpharma") return
        if (uri.host == "pair") uri.getQueryParameter("qr")?.let(vm::onQrText)
    }
}
