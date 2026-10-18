package com.rxpharma.scanner.ui

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.rxpharma.scanner.shop.DictationError
import com.rxpharma.scanner.shop.StationMode
import com.rxpharma.scanner.shop.VoiceLang
import com.rxpharma.scanner.shop.VoiceText

private val IDLE = Color(0xFF1F5FBF)
private val LISTENING = Color(0xFF0F6E4A)
private val FAIL = Color(0xFFC0392B)
private val OK = Color(0xFF0F8A52)

/**
 * This phone as the counter's microphone: hold the button, speak, let go. The phone's own speech service turns it
 * into text and the shop PC shows it for the pharmacist to confirm. Nothing is added to a bill from here.
 */
@Composable
fun VoiceCard(state: UiState, vm: MainViewModel) {
    val v = state.voice
    val context = LocalContext.current
    var granted by remember {
        mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED)
    }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        granted = it
        if (!it) vm.voiceDenied()
    }
    val available = remember { vm.voiceAvailable() }
    val mode = state.station?.effectiveMode ?: StationMode.IDLE

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Speak to the shop PC", style = MaterialTheme.typography.titleMedium)
        Text(VoiceText.hint(mode, state.stationOnline), style = MaterialTheme.typography.bodySmall)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            VoiceLang.entries.forEach { lang ->
                if (lang == v.lang) Button(onClick = { vm.setVoiceLang(lang) }, enabled = !v.listening) { Text(lang.label) }
                else OutlinedButton(onClick = { vm.setVoiceLang(lang) }, enabled = !v.listening) { Text(lang.label) }
            }
        }
        if (!available) {
            Text(DictationError.NO_ENGINE.message, color = FAIL)
        } else {
            val label = when {
                v.sending -> "Sending..."
                v.listening -> "Listening - let go to send"
                else -> "Hold to talk"
            }
            Box(
                Modifier.fillMaxWidth().height(72.dp).clip(RoundedCornerShape(36.dp))
                    .background(if (v.listening) LISTENING else IDLE)
                    .semantics { contentDescription = label; role = Role.Button }
                    .pointerInput(granted, v.sending) {
                        detectTapGestures(onPress = {
                            if (!granted) {
                                permission.launch(Manifest.permission.RECORD_AUDIO)
                            } else {
                                vm.voiceStart()
                                tryAwaitRelease()
                                vm.voiceStop()
                            }
                        })
                    },
                contentAlignment = Alignment.Center,
            ) { Text(label, color = Color.White, fontWeight = FontWeight.Bold) }
        }
        if (v.partial.isNotBlank()) Text(v.partial)
        v.last?.let { Text(it, fontWeight = FontWeight.Bold) }
        v.note?.let { Text(it, color = OK) }
        v.problem?.let { Text(it, color = FAIL) }
        Text(VoiceText.PRIVACY, style = MaterialTheme.typography.bodySmall)
    }
}
