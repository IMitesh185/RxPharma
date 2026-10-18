package com.rxpharma.scanner.ui

import android.graphics.Bitmap
import android.os.Build
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.rxpharma.scanner.device.QrAnalyzer
import com.rxpharma.scanner.shop.StationMode

private val BLUE = Color(0xFF1F5FBF)
private val GREEN = Color(0xFF0F6E4A)
private val WARN = Color(0xFFB7791F)
private val BAD = Color(0xFFC0392B)
private val GOOD = Color(0xFF0F8A52)

@Composable
fun MainScreen(vm: MainViewModel) {
    val state by vm.state.collectAsState()
    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(state.message) {
        state.message?.let { snackbar.showSnackbar(it); vm.messageShown() }
    }
    Scaffold(snackbarHost = { SnackbarHost(snackbar) }) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            when {
                state.server == null -> PairScreen(state, vm)
                state.prescription != null -> PrescriptionScreen(state, state.prescription!!, vm)
                else -> HomeScreen(state, vm)
            }
        }
    }
}

@Composable
private fun Banner(text: String, color: Color) {
    Text(text, color = Color.White, fontWeight = FontWeight.Bold,
        modifier = Modifier.fillMaxWidth().background(color).padding(horizontal = 12.dp, vertical = 8.dp))
}

/** What the shop PC screen this phone is bound to is doing, live. */
@Composable
private fun StationBanner(state: UiState) {
    val station = state.station
    val (text, color) = when {
        !state.stationOnline -> "Station: can't reach the shop PC" to BAD
        station == null -> "Station: checking..." to Color.Gray
        else -> when (station.effectiveMode) {
            StationMode.COUNTER -> "Station: ${station.label()}" to GREEN
            StationMode.RECEIVING -> "Station: ${station.label()}" to BLUE
            StationMode.IDLE -> "Station: idle - nothing is open on the shop PC screen" to Color.Gray
        }
    }
    Banner(text, color)
}

// ---- pairing ---------------------------------------------------------------

@Composable
private fun PairScreen(state: UiState, vm: MainViewModel) {
    val qr = state.pairingQr
    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Pair with the shop", style = MaterialTheme.typography.headlineSmall)
        if (qr == null) {
            Text("On the shop PC open Settings, then Phones, then Show pairing code. Point this camera at the code.")
            CameraPermission {
                val analyzer = remember { QrAnalyzer { text -> vm.onQrText(text) } }
                CameraBox(Modifier.fillMaxWidth().aspectRatio(3f / 4f), analyzer = analyzer)
            }
        } else {
            Text("Shop PC: ${qr.server}", fontWeight = FontWeight.Bold)
            var owner by rememberSaveable { mutableStateOf("") }
            var name by rememberSaveable { mutableStateOf(Build.MODEL ?: "Phone") }
            OutlinedTextField(owner, { owner = it }, label = { Text("Your name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(name, { name = it }, label = { Text("This phone's name") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            Text("What this phone records is saved under your name.", style = MaterialTheme.typography.bodySmall)
            Button(onClick = { vm.pair(owner, name) }, enabled = !state.busy && owner.isNotBlank(), modifier = Modifier.fillMaxWidth()) {
                Text(if (state.busy) "Pairing..." else "Pair")
            }
            TextButton(onClick = vm::cancelPairing) { Text("Scan the code again") }
        }
    }
}

// ---- main screen -----------------------------------------------------------

@Composable
private fun HomeScreen(state: UiState, vm: MainViewModel) {
    var confirmUnpair by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize()) {
        Banner("PAIRED  ·  ${state.server?.name.orEmpty()}", BLUE)
        StationBanner(state)
        state.connection?.let { Banner(it, BAD) }
        if (state.waiting > 0) Banner(PrescriptionText.waiting(state.waiting), WARN)
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            VoiceCard(state, vm)
            Text("Prescription", style = MaterialTheme.typography.titleMedium)
            Text("Take a photo of a prescription and attach it to the bill on the shop PC. The photo is only kept with the bill. It is not read.")
            Text(PrescriptionText.billHint(state.saleId), style = MaterialTheme.typography.bodySmall)
            Button(onClick = vm::openPrescription, modifier = Modifier.fillMaxWidth()) { Text("Attach a prescription") }
        }
        TextButton(onClick = { confirmUnpair = true }, modifier = Modifier.padding(8.dp)) {
            Text("Paired as ${state.server?.deviceName.orEmpty()} (${state.server?.owner.orEmpty()}) - remove pairing")
        }
    }
    if (confirmUnpair) AlertDialog(
        onDismissRequest = { confirmUnpair = false },
        title = { Text("Remove pairing?") },
        text = { Text("This phone will stop working with the shop until it is paired again.") },
        confirmButton = { TextButton(onClick = { confirmUnpair = false; vm.unpair() }) { Text("Remove") } },
        dismissButton = { TextButton(onClick = { confirmUnpair = false }) { Text("Keep") } },
    )
}

// ---- prescription ----------------------------------------------------------

@Composable
private fun PrescriptionScreen(state: UiState, p: PrescriptionUi, vm: MainViewModel) {
    BackHandler(enabled = p.step != Step.SENDING) { vm.closePrescription() }
    Column(Modifier.fillMaxSize()) {
        StationBanner(state)
        when (p.step) {
            Step.CAMERA -> CameraStep(p, vm)
            Step.CHECK -> CheckStep(state, p, vm)
            Step.SENDING -> Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally) {
                CircularProgressIndicator()
                Text("Sending...", Modifier.padding(top = 12.dp))
            }
            Step.DONE -> DoneStep(p, vm)
        }
    }
}

@Composable
private fun CameraStep(p: PrescriptionUi, vm: MainViewModel) {
    val taker = remember { PhotoTaker() }
    Column(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Hold the phone flat over the prescription so all of it shows, then take the photo.")
        CameraPermission {
            CameraBox(Modifier.weight(1f).fillMaxWidth(), taker = taker)
        }
        p.problem?.let { Text(it, color = BAD) }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = vm::closePrescription, modifier = Modifier.weight(1f)) { Text("Cancel") }
            Button(
                onClick = {
                    vm.shutterPressed()
                    taker.take(vm::photoTaken, vm::photoFailed)
                },
                enabled = !p.working, modifier = Modifier.weight(1f),
            ) { Text(if (p.working) "Please wait..." else "Take photo") }
        }
    }
}

@Composable
private fun CheckStep(state: UiState, p: PrescriptionUi, vm: MainViewModel) {
    val picture: Bitmap? = remember(p.id) { p.photo?.let { decodePreview(it) } }
    val onBill = state.saleId.isNotBlank()
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        picture?.let {
            Image(it.asImageBitmap(), contentDescription = "The prescription photo", contentScale = ContentScale.Fit,
                modifier = Modifier.fillMaxWidth().aspectRatio(3f / 4f))
        }
        Text(PrescriptionText.billHint(state.saleId), fontWeight = FontWeight.Bold)
        if (!onBill) {
            OutlinedTextField(p.billNo, vm::setBillNo, label = { Text("Bill number") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        }
        OutlinedTextField(p.note, vm::setNote, label = { Text("Note (optional)") }, modifier = Modifier.fillMaxWidth())
        p.problem?.let { Text(it, color = BAD) }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = vm::retake, modifier = Modifier.weight(1f)) { Text("Retake") }
            Button(onClick = vm::attach, modifier = Modifier.weight(1f)) { Text("Attach") }
        }
    }
}

@Composable
private fun DoneStep(p: PrescriptionUi, vm: MainViewModel) {
    val outcome = p.outcome
    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (outcome != null) {
            val color = when (outcome.kind) {
                OutcomeKind.ATTACHED -> GOOD
                OutcomeKind.SAVED -> WARN
                OutcomeKind.REFUSED -> BAD
            }
            Text(outcome.text, color = color, style = MaterialTheme.typography.titleMedium)
        }
        if (outcome?.kind == OutcomeKind.REFUSED) {
            Button(onClick = vm::tryAgain, modifier = Modifier.fillMaxWidth()) { Text("Try again") }
            OutlinedButton(onClick = vm::closePrescription, modifier = Modifier.fillMaxWidth()) { Text("Cancel") }
        } else {
            Button(onClick = vm::closePrescription, modifier = Modifier.fillMaxWidth()) { Text("Done") }
            OutlinedButton(onClick = vm::retake, modifier = Modifier.fillMaxWidth()) { Text("Attach another prescription") }
        }
    }
}
