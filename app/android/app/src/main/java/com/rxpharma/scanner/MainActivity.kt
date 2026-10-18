package com.rxpharma.scanner

import android.content.Intent
import android.graphics.BitmapFactory
import android.os.Bundle
import android.view.KeyEvent
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color
import com.rxpharma.scanner.shop.StationMode
import com.rxpharma.scanner.ui.ScannerScreen
import com.rxpharma.scanner.ui.ScannerViewModel
import java.io.File

class MainActivity : ComponentActivity() {
    private val vm: ScannerViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        handleTestLink(intent)
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(primary = Color(0xFF1F5FBF))) { ScannerScreen(vm) }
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

    /** The volume-down key is the shutter on the counter and mat screens. */
    override fun onKeyDown(keyCode: Int, event: KeyEvent?): Boolean {
        if (keyCode == KeyEvent.KEYCODE_VOLUME_DOWN && (event?.repeatCount ?: 0) == 0 && vm.onVolumeDown()) return true
        return super.onKeyDown(keyCode, event)
    }

    /** Swallows the key's release as well, so the phone's volume does not move. */
    override fun onKeyUp(keyCode: Int, event: KeyEvent?): Boolean {
        if (keyCode == KeyEvent.KEYCODE_VOLUME_DOWN && vm.state.value.let { it.mat != null || it.stationMode == StationMode.COUNTER }) return true
        return super.onKeyUp(keyCode, event)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleTestLink(intent)
    }

    /**
     * Debug builds only (the link is declared in src/debug): drive the app from a PC
     * for testing - pair from a QR's text, or read a test photo pushed into the app's
     * files/test folder - without pointing the camera at anything.
     */
    private fun handleTestLink(intent: Intent?) {
        if (!BuildConfig.DEBUG) return
        val uri = intent?.data ?: return
        if (uri.scheme != "rxpharma") return
        when (uri.host) {
            "pair" -> uri.getQueryParameter("qr")?.let(vm::onQrText)
            "scan-file" -> uri.getQueryParameter("name")?.let { name ->
                val file = File(File(filesDir, "test"), File(name).name)
                if (file.exists()) BitmapFactory.decodeFile(file.path)?.let(vm::onPhoto)
            }
        }
    }
}
