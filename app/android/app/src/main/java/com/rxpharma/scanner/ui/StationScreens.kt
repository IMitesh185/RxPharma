package com.rxpharma.scanner.ui

import android.graphics.Paint
import android.util.Size
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.Canvas
import androidx.compose.ui.graphics.toArgb
import com.rxpharma.scanner.capture.CaptureConfig
import com.rxpharma.scanner.capture.Lighting
import com.rxpharma.scanner.capture.TorchPolicy
import com.rxpharma.scanner.mat.MatFrameInfo
import com.rxpharma.scanner.mat.MatLayouts
import com.rxpharma.scanner.mat.TextQuality
import com.rxpharma.scanner.shop.CounterResult
import com.rxpharma.scanner.shop.MatSlot
import com.rxpharma.scanner.shop.SlotChip
import com.rxpharma.scanner.shop.StationMode
import kotlin.math.max

private val COUNTER_GREEN = Color(0xFF0F6E4A)

/** What the shop PC screen this phone is bound to is doing, live. */
@Composable
internal fun StationBanner(state: UiState) {
    val station = state.station
    val (text, color) = when {
        !state.stationOnline -> "Station: can't reach the shop PC" to BAD
        station == null -> "Station: checking..." to Color.Gray
        else -> when (station.effectiveMode) {
            StationMode.COUNTER -> "Station: ${station.label()}" to COUNTER_GREEN
            StationMode.RECEIVING -> "Station: ${station.label()}" to RECEIVING_BLUE
            StationMode.IDLE -> "Station: idle - nothing is open on the shop PC screen" to Color.Gray
        }
    }
    Banner(text, color)
}

private fun chipColor(chip: SlotChip): Color = when (chip) {
    SlotChip.MATCHED -> GOOD
    SlotChip.CHECK -> WARN
    SlotChip.NOT_ON_BILL, SlotChip.UNREAD -> BAD
    SlotChip.EMPTY -> Color(0xFF7A869A)
    SlotChip.PENDING -> Color.Gray
}

@Composable
private fun SlotChipView(chip: SlotChip) {
    Text(chip.label, color = Color.White, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.Bold,
        modifier = Modifier.background(chipColor(chip), RoundedCornerShape(10.dp)).padding(horizontal = 8.dp, vertical = 3.dp))
}

// ---- counter ---------------------------------------------------------------

@Composable
internal fun CounterScreen(state: UiState, vm: ScannerViewModel) {
    var settings by remember { mutableStateOf(false) }
    val counter = state.counter
    Column(Modifier.fillMaxSize()) {
        Banner("COUNTER  ·  ${state.server?.name.orEmpty()}", COUNTER_GREEN)
        StationBanner(state)
        state.connection?.let { Banner(it, BAD) }
        if (state.waiting > 0) Banner("${state.waiting} scan${if (state.waiting == 1) "" else "s"} waiting to send", WARN)
        state.config.torch.reminder?.let { Text(it, Modifier.padding(horizontal = 12.dp, vertical = 4.dp), color = WARN) }
        Box(Modifier.fillMaxWidth().weight(1f)) {
            CameraPermission { CameraBox(Modifier.fillMaxSize(), rig = vm.rig) }
            Button(
                onClick = vm::counterShoot, enabled = !counter.busy, shape = CircleShape,
                modifier = Modifier.align(Alignment.BottomCenter).padding(12.dp).size(92.dp).semantics { contentDescription = "Scan strip" },
            ) { Text(if (counter.busy) "..." else "Scan") }
        }
        CounterResultCard(counter, vm)
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Point at the strip and press Scan or the volume-down key.", Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
            TextButton(onClick = { settings = true }) { Text("Settings") }
        }
    }
    if (settings) CaptureSettingsDialog(state.config, vm::updateConfig) { settings = false }
}

private fun verdictWords(result: CounterResult): String = when (result.verdict) {
    "confident" -> "OK - exact batch and expiry"
    "check" -> "Check"
    "ambiguous" -> "Which batch?"
    else -> "Not matched"
}

@Composable
private fun CounterResultCard(counter: CounterUi, vm: ScannerViewModel) {
    if (counter.status.isEmpty()) return
    val result = counter.result
    val color = when {
        counter.status == "done" && result != null -> when (result.outcome) {
            CounterResult.Outcome.CONFIDENT -> GOOD
            CounterResult.Outcome.CHECK -> WARN
            CounterResult.Outcome.UNMATCHED -> BAD
        }
        counter.status == "done" -> GOOD
        counter.status == "retake" || counter.status == "refused" -> BAD
        else -> Color.Gray
    }
    Card(Modifier.fillMaxWidth().padding(8.dp), colors = CardDefaults.cardColors(containerColor = color.copy(alpha = 0.12f))) {
        Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (result != null) {
                Text(result.medName.ifBlank { "Unknown medicine" }, color = color, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleMedium)
                Text("Batch: ${result.batchNo.ifBlank { result.readBatch.ifBlank { "-" } }}   Verdict: ${verdictWords(result)}")
                if (result.reason.isNotBlank()) Text(result.reason, style = MaterialTheme.typography.bodySmall)
            } else {
                Text(counter.message, color = color, fontWeight = FontWeight.Bold)
            }
            counter.note?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
            if (counter.status != "taking" && counter.status != "sending") TextButton(onClick = vm::dismissCounter) { Text("Dismiss") }
        }
    }
}

// ---- mat ---------------------------------------------------------------------

@Composable
internal fun MatScreen(state: UiState, vm: ScannerViewModel) {
    val mat = state.mat ?: return
    val frame by vm.matFrame.collectAsState()
    val layout = MatLayouts.byName(mat.layout) ?: MatLayouts.A4_6
    val analyzer = remember { MatAnalyzer { markers, w, h -> vm.onMatFrame(markers, w, h) } }
    var settings by remember { mutableStateOf(false) }
    val chips = remember(mat.status) { mat.status?.slots?.associate { it.slot to it.chip() }.orEmpty() }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        Row(Modifier.fillMaxWidth().background(RECEIVING_BLUE), verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = vm::closeMat) { Text("< Back", color = Color.White) }
            Text("MAT  ·  ${layout.label}", color = Color.White, fontWeight = FontWeight.Bold)
        }
        StationBanner(state)
        state.connection?.let { Banner(it, BAD) }
        Row(Modifier.padding(horizontal = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            MatLayouts.all.forEach { l ->
                FilterChip(selected = l.name == mat.layout, onClick = { if (l.name != mat.layout) vm.setMatLayout(l.name) }, label = { Text(l.label) })
            }
            Spacer(Modifier.weight(1f))
            TextButton(onClick = vm::newMat) { Text("New mat") }
        }
        state.config.torch.reminder?.let { Text(it, Modifier.padding(horizontal = 12.dp, vertical = 2.dp), color = WARN) }
        Box(Modifier.fillMaxWidth().aspectRatio(3f / 4f)) {
            CameraPermission {
                CameraBox(Modifier.fillMaxSize(), analyzer = analyzer, rig = vm.rig, highRes = true, analysisSize = Size(1280, 960))
            }
            MatOverlay(frame, chips)
        }
        GuideLine(frame)
        Row(Modifier.fillMaxWidth().padding(8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Button(
                onClick = vm::matShoot, enabled = !mat.busy && state.stationMode == StationMode.RECEIVING,
                modifier = Modifier.weight(1f).semantics { contentDescription = "Take mat photo" },
            ) { Text(if (mat.busy) "Taking..." else mat.rescan?.let { "Photo for slot $it" } ?: "Take mat photo") }
            if (mat.rescan != null) OutlinedButton(onClick = vm::cancelRescan) { Text("Cancel") }
            TextButton(onClick = { settings = true }) { Text("Settings") }
        }
        mat.message?.let { Text(it, Modifier.padding(horizontal = 12.dp, vertical = 2.dp)) }
        if (mat.waiting > 0) {
            Text("${mat.waiting} photo${if (mat.waiting == 1) "" else "s"} kept on this phone, waiting to upload.", Modifier.padding(horizontal = 12.dp), color = WARN)
        }
        mat.warnings.forEach { Text(it, Modifier.padding(horizontal = 12.dp), color = WARN, style = MaterialTheme.typography.bodySmall) }
        mat.status?.let { status ->
            Text(StationText.summary(status) + if (status.done) "" else " (reading...)", Modifier.padding(12.dp), fontWeight = FontWeight.Bold)
            Column(Modifier.padding(horizontal = 8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                status.slots.forEach { slot -> SlotRow(slot, vm, enabled = !mat.busy) }
            }
        }
        Text("This screen only shows the result. Confirm the slots on the shop PC.", Modifier.padding(12.dp), style = MaterialTheme.typography.bodySmall)
    }
    if (settings) CaptureSettingsDialog(state.config, vm::updateConfig) { settings = false }
}

@Composable
private fun SlotRow(slot: MatSlot, vm: ScannerViewModel, enabled: Boolean) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        SlotChipView(slot.chip())
        Spacer(Modifier.width(8.dp))
        Column(Modifier.weight(1f)) {
            Text(StationText.slotLine(slot), style = MaterialTheme.typography.bodyMedium)
            if (slot.reason.isNotBlank() && slot.chip() != SlotChip.MATCHED) Text(slot.reason, style = MaterialTheme.typography.bodySmall)
        }
        TextButton(onClick = { vm.startRescan(slot.slot) }, enabled = enabled) { Text("Rescan slot ${slot.slot}") }
    }
}

@Composable
private fun GuideLine(frame: MatFrameInfo) {
    val g = frame.guidance
    val (text, color) = when {
        g == null -> "Detected 0/4 markers. Point the camera at the mat." to Color.Gray
        g.ready -> "${g.headline} · Ready" to GOOD
        else -> "${g.headline} · ${g.hint}" to WARN
    }
    Column(Modifier.padding(horizontal = 12.dp, vertical = 4.dp)) {
        Text(text, color = color, fontWeight = FontWeight.Bold)
        if (g != null && g.markersFound > 0) {
            val q = when (g.textQuality) {
                TextQuality.TOO_SMALL -> "too small"
                TextQuality.OK -> "ok"
                TextQuality.GOOD -> "good"
                TextQuality.UNKNOWN -> "-"
            }
            Text("Text height ≈ ${g.textPx.toInt()} px ($q) · mat fills ${(g.fill * 100).toInt()}% · tilt ${g.tiltDeg.toInt()}°",
                style = MaterialTheme.typography.bodySmall)
        }
    }
}

/** The slot boxes, numbered, laid over the preview (which is centre-cropped to fill, like the view under it). */
@Composable
private fun MatOverlay(frame: MatFrameInfo, chips: Map<Int, SlotChip>) {
    val quads = frame.overlay
    if (quads == null || frame.frameWidth == 0) return
    Canvas(Modifier.fillMaxSize()) {
        val scale = max(size.width / frame.frameWidth, size.height / frame.frameHeight)
        val dx = (size.width - frame.frameWidth * scale) / 2
        val dy = (size.height - frame.frameHeight * scale) / 2
        fun map(p: com.rxpharma.scanner.mat.Pt) = Offset((p.x * scale + dx).toFloat(), (p.y * scale + dy).toFloat())
        val paint = Paint().apply { color = Color.White.toArgb(); textSize = 15f * density; textAlign = Paint.Align.CENTER; isAntiAlias = true; isFakeBoldText = true }
        for (q in quads) {
            val pts = q.corners.map(::map)
            val color = chips[q.slot]?.let { chipColor(it) } ?: Color(0xFF1F5FBF)
            val path = Path().apply {
                moveTo(pts[0].x, pts[0].y)
                for (i in 1 until 4) lineTo(pts[i].x, pts[i].y)
                close()
            }
            drawPath(path, color.copy(alpha = 0.18f))
            drawPath(path, color, style = Stroke(width = 2.5f * density))
            val cx = pts.map { it.x }.average().toFloat()
            val cy = pts.map { it.y }.average().toFloat()
            drawContext.canvas.nativeCanvas.drawText(q.slot.toString(), cx, cy + paint.textSize / 3, paint)
        }
    }
}

// ---- settings --------------------------------------------------------------

@Composable
internal fun CaptureSettingsDialog(config: CaptureConfig, change: ((CaptureConfig) -> CaptureConfig) -> Unit, onClose: () -> Unit) {
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text("Capture settings") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.verticalScroll(rememberScrollState())) {
                Text("Torch", fontWeight = FontWeight.Bold)
                TorchPolicy.entries.forEach { policy ->
                    FilterChip(selected = config.torch == policy, onClick = { change { it.copy(torch = policy) } }, label = { Text(policy.label) })
                }
                config.torch.reminder?.let { Text(it, color = WARN, style = MaterialTheme.typography.bodySmall) }
                Text("Lighting in the shop", fontWeight = FontWeight.Bold)
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Lighting.entries.filter { it != Lighting.UNSET }.forEach { l ->
                        FilterChip(selected = config.lighting == l, onClick = { change { it.copy(lighting = if (it.lighting == l) Lighting.UNSET else l) } },
                            label = { Text(l.label) })
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Trial mode", fontWeight = FontWeight.Bold)
                        Text("Logs how each strip was photographed on the shop PC, so the settings can be compared.", style = MaterialTheme.typography.bodySmall)
                    }
                    Switch(checked = config.trial, onCheckedChange = { on -> change { it.copy(trial = on) } })
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Photos per scan: ${config.burst}", Modifier.weight(1f))
                    TextButton(onClick = { change { it.copy(burst = (it.burst - 1).coerceAtLeast(1)) } }) { Text("-") }
                    TextButton(onClick = { change { it.copy(burst = (it.burst + 1).coerceAtMost(CaptureConfig.MAX_BURST)) } }) { Text("+") }
                }
            }
        },
        confirmButton = { TextButton(onClick = onClose) { Text("Done") } },
    )
}
