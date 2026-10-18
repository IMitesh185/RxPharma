package com.rxpharma.scanner.ui

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Build
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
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
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import com.rxpharma.scanner.device.QrAnalyzer
import com.rxpharma.scanner.shop.BatchDiff
import com.rxpharma.scanner.shop.Bill
import com.rxpharma.scanner.shop.BillLine
import com.rxpharma.scanner.shop.Outbox
import com.rxpharma.scanner.shop.StationMode
import com.rxpharma.scanner.shop.Summary

internal val RECEIVING_BLUE = Color(0xFF1F5FBF)
internal val GOOD = Color(0xFF0F8A52)
internal val WARN = Color(0xFFB7791F)
internal val BAD = Color(0xFFC0392B)

@Composable
fun ScannerScreen(vm: ScannerViewModel) {
    val state by vm.state.collectAsState()
    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(state.message) {
        state.message?.let { snackbar.showSnackbar(it); vm.messageShown() }
    }
    Scaffold(snackbarHost = { SnackbarHost(snackbar) }) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            when {
                state.server == null -> PairScreen(state, vm)
                state.mat != null -> MatScreen(state, vm)
                state.stationMode == StationMode.COUNTER -> CounterScreen(state, vm)
                state.bill != null -> BillScreen(state, state.bill!!, vm)
                else -> BillsScreen(state, vm)
            }
        }
    }
}

@Composable
internal fun Banner(text: String, color: Color) {
    Text(text, color = Color.White, fontWeight = FontWeight.Bold,
        modifier = Modifier.fillMaxWidth().background(color).padding(horizontal = 12.dp, vertical = 8.dp))
}

// ---- pairing ---------------------------------------------------------------

@Composable
private fun PairScreen(state: UiState, vm: ScannerViewModel) {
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

// ---- bills -----------------------------------------------------------------

@Composable
private fun BillsScreen(state: UiState, vm: ScannerViewModel) {
    var confirmUnpair by remember { mutableStateOf(false) }
    var settings by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize()) {
        Banner("RECEIVING  ·  ${state.server?.name.orEmpty()}", RECEIVING_BLUE)
        StationBanner(state)
        state.connection?.let { Banner(it, BAD) }
        if (state.waiting > 0) Banner("${state.waiting} scan${if (state.waiting == 1) "" else "s"} waiting to send", WARN)
        Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Bills to receive", style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
            if (state.stationMode == StationMode.RECEIVING) {
                Button(onClick = vm::openMat) { Text("Mat") }
                Spacer(Modifier.width(8.dp))
            }
            OutlinedButton(onClick = vm::refreshBills) { Text("Refresh") }
        }
        if (state.bills.isEmpty()) {
            Text("No bills are waiting. Bring a bill into Receiving on the shop PC.", Modifier.padding(16.dp))
        }
        LazyColumn(Modifier.weight(1f).padding(horizontal = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(state.bills, key = { it.receiptId }) { bill ->
                Card(onClick = { vm.openBill(bill.receiptId) }, modifier = Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp)) {
                        Text("${bill.invoiceNo}  ·  ${bill.distributor}", fontWeight = FontWeight.Bold)
                        Text("${bill.checkedCount} of ${bill.lineCount} lines checked  ·  ${bill.date}", style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
        TextButton(onClick = { settings = true }, modifier = Modifier.padding(horizontal = 8.dp)) { Text("Capture settings (torch, trial mode, lighting)") }
        TextButton(onClick = { confirmUnpair = true }, modifier = Modifier.padding(8.dp)) {
            Text("Paired as ${state.server?.deviceName.orEmpty()} (${state.server?.owner.orEmpty()}) - remove pairing")
        }
    }
    if (settings) CaptureSettingsDialog(state.config, vm::updateConfig) { settings = false }
    if (confirmUnpair) AlertDialog(
        onDismissRequest = { confirmUnpair = false },
        title = { Text("Remove pairing?") },
        text = { Text("This phone will stop working with the shop until it is paired again.") },
        confirmButton = { TextButton(onClick = { confirmUnpair = false; vm.unpair() }) { Text("Remove") } },
        dismissButton = { TextButton(onClick = { confirmUnpair = false }) { Text("Keep") } },
    )
}

// ---- one bill --------------------------------------------------------------

@Composable
private fun BillScreen(state: UiState, bill: Bill, vm: ScannerViewModel) {
    val taker = remember { PhotoTaker() }
    var torch by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().background(RECEIVING_BLUE), verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = vm::closeBill) { Text("< Bills", color = Color.White) }
            Text("RECEIVING  ·  ${bill.invoiceNo}  ·  ${bill.distributor}", color = Color.White, fontWeight = FontWeight.Bold,
                modifier = Modifier.weight(1f))
            if (state.stationMode == StationMode.RECEIVING) TextButton(onClick = vm::openMat) { Text("Mat", color = Color.White) }
        }
        StationBanner(state)
        state.connection?.let { Banner(it, BAD) }
        val full = state.waiting >= Outbox.MAX_QUEUED
        if (full) Banner("${state.waiting} scans are waiting to send. Get back in range of the shop PC to carry on.", BAD)
        Box(Modifier.fillMaxWidth().height(240.dp)) {
            CameraPermission { CameraBox(Modifier.fillMaxSize(), taker = taker) }
            Row(Modifier.align(Alignment.BottomCenter).padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
                OutlinedButton(onClick = { torch = !torch; taker.torch(torch) }) { Text(if (torch) "Light off" else "Light on") }
                Spacer(Modifier.width(16.dp))
                Button(
                    onClick = { taker.take(vm::onPhoto, vm::cameraError) },
                    enabled = !state.reading && !full, shape = CircleShape,
                    modifier = Modifier.size(84.dp).semantics { contentDescription = "Scan strip" },
                ) { Text(if (state.reading) "..." else "Scan") }
            }
        }
        StatusLine(state)
        ResultCard(state, bill, vm)
        LazyColumn(Modifier.weight(1f).padding(horizontal = 8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            items(bill.lines, key = { it.lineId }) { line ->
                LineRow(line, bill, state, vm)
            }
        }
        Button(onClick = vm::loadSummary, modifier = Modifier.fillMaxWidth().padding(8.dp)) { Text("Summary / Add to stock") }
    }
    state.summary?.let { SummaryDialog(it, vm) }
}

@Composable
private fun StatusLine(state: UiState) {
    val text = when {
        state.reading -> "Reading the strip..."
        state.waiting > 0 -> "${state.waiting} scan${if (state.waiting == 1) "" else "s"} waiting to send"
        else -> null
    }
    text?.let { Text(it, Modifier.padding(horizontal = 12.dp, vertical = 4.dp), color = WARN) }
}

@Composable
private fun ResultCard(state: UiState, bill: Bill, vm: ScannerViewModel) {
    val last = state.last ?: return
    val p = last.proposal
    val color = when {
        last.status == "used" || p?.verdict == "match" -> GOOD
        last.status == "refused" || last.status == "unread" || p?.verdict == "not_on_bill" || p?.verdict == "unread" -> BAD
        last.status == "sending" -> Color.Gray
        else -> WARN
    }
    val ladder = remember(last, bill, state.selectedLine) { Ladder.of(last, bill, state.selectedLine) }
    Card(Modifier.fillMaxWidth().padding(8.dp), colors = CardDefaults.cardColors(containerColor = color.copy(alpha = 0.12f))) {
        Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(if (last.status == "used") "Used: ${last.message}" else last.message, color = color, fontWeight = FontWeight.Bold)
            last.advice?.let { Text(it) }
            if (last.status == "unread" || ladder.billed != null) StripPicture(last.crop, Modifier.fillMaxWidth().height(110.dp))
            LadderSteps(last, ladder, vm)
            if (p != null && last.status == "proposed") {
                if (p.verdict == "ambiguous") {
                    val choices = p.choices.mapNotNull { bill.line(it) }
                    choices.forEach { line ->
                        OutlinedButton(onClick = { vm.useScan(last.scanId, line.lineId, p.batchNo, p.exp, p.mrp) },
                            enabled = p.batchNo.isNotBlank() && p.exp.isNotBlank(), modifier = Modifier.fillMaxWidth()) {
                            Text("It is ${line.medName} (billed ${line.batchNo})")
                        }
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (p.lineId.isNotBlank() && p.verdict != "ambiguous") {
                        Button(onClick = { vm.useScan(last.scanId, p.lineId, p.batchNo, p.exp, p.mrp) },
                            enabled = p.batchNo.isNotBlank() && p.exp.isNotBlank() && "expired" !in p.flags,
                            colors = ButtonDefaults.buttonColors(containerColor = GOOD)) { Text("Use") }
                    }
                    OutlinedButton(onClick = { vm.discardScan(last.scanId) }) { Text("Discard") }
                }
            }
        }
    }
}

/** When a strip did not read cleanly: the near batch, the billed batches as buttons, typing, the shop PC. */
@Composable
private fun LadderSteps(last: LastScan, ladder: Ladder, vm: ScannerViewModel) {
    val billed = ladder.billed
    val line = ladder.line
    if (billed != null && ladder.read != null && line != null) {
        val differing = remember(ladder.read, billed) { BatchDiff.differing(ladder.read, billed.batchNo) }
        Text(buildAnnotatedString {
            append("Read ")
            appendBatch(ladder.read, differing)
            append("  ·  billed ")
            withStyle(SpanStyle(fontWeight = FontWeight.Bold)) { append(billed.batchNo) }
        })
        Button(onClick = { vm.useBilled(line, billed) }, colors = ButtonDefaults.buttonColors(containerColor = GOOD),
            modifier = Modifier.fillMaxWidth()) { Text("It is ${billed.batchNo} (as billed)") }
    }
    if (ladder.pick.isNotEmpty() && line != null) {
        Text("Or pick the batch on the strip - ${line.medName}:", style = MaterialTheme.typography.bodySmall)
        ladder.pick.forEach { b ->
            OutlinedButton(onClick = { vm.useBilled(line, b) }, modifier = Modifier.fillMaxWidth().height(52.dp)) {
                Text("${b.batchNo}  ·  exp ${shortExpiry(b.exp)}", fontWeight = FontWeight.Bold)
            }
        }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        if (line != null) ManualEntry(line, vm, last.crop)
        if (ladder.canReadAnyway) OutlinedButton(onClick = vm::readAnyway) { Text("Read anyway") }
        if (ladder.canAskPc) OutlinedButton(onClick = vm::askPcToRead) { Text("Ask the shop PC") }
    }
    if (line == null && (last.status == "unread" || ladder.canAskPc)) {
        Text("Tap the bill line below to pick or type the batch.", style = MaterialTheme.typography.bodySmall)
    }
}

private fun androidx.compose.ui.text.AnnotatedString.Builder.appendBatch(batch: String, differing: Set<Int>) {
    var k = 0
    for (c in batch) {
        if (c.isLetterOrDigit()) {
            if (k in differing) {
                withStyle(SpanStyle(color = BAD, fontWeight = FontWeight.Bold, background = BAD.copy(alpha = 0.15f))) { append(c) }
            } else {
                append(c)
            }
            k++
        } else {
            append(c)
        }
    }
}

/** 2028-04-30 -> 04/28, the way it is printed on the strip. */
private fun shortExpiry(iso: String): String {
    val m = Regex("^(\\d{4})-(\\d{2})").find(iso) ?: return iso
    return "${m.groupValues[2]}/${m.groupValues[1].takeLast(2)}"
}

@Composable
private fun StripPicture(bytes: ByteArray?, modifier: Modifier) {
    val bitmap = remember(bytes) { bytes?.let { decodeSampled(it, 1200) } } ?: return
    Image(bitmap.asImageBitmap(), contentDescription = "Picture of the strip", modifier = modifier, contentScale = ContentScale.Fit)
}

private fun decodeSampled(bytes: ByteArray, side: Int): Bitmap? {
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
    var sample = 1
    while (maxOf(bounds.outWidth, bounds.outHeight) / (sample * 2) >= side) sample *= 2
    return BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply { inSampleSize = sample })
}

@Composable
private fun LineRow(line: BillLine, bill: Bill, state: UiState, vm: ScannerViewModel) {
    val selected = state.selectedLine == line.lineId
    val counted = bill.totalCounted(line.lineId)
    val status = when {
        line.lineId in bill.recount -> "recounted - confirm again"
        line.verified -> "checked: ${line.receivedQty} of ${line.orderedQty}"
        counted > 0 -> "counted $counted of ${line.orderedQty}"
        else -> "billed ${line.orderedQty}"
    }
    Card(Modifier.fillMaxWidth().clickable { vm.selectLine(line.lineId) },
        colors = CardDefaults.cardColors(containerColor = if (selected) RECEIVING_BLUE.copy(alpha = 0.10f) else MaterialTheme.colorScheme.surfaceVariant)) {
        Column(Modifier.padding(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(line.medName, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                Text(status, color = if (line.verified && line.lineId !in bill.recount) GOOD else WARN, style = MaterialTheme.typography.bodySmall)
            }
            Text("Bill: ${line.orderedQty} × ${line.batchNo.ifBlank { "-" }} · exp ${line.exp.ifBlank { "-" }}", style = MaterialTheme.typography.bodySmall)
            if (selected) LinePanel(line, bill, state, vm)
        }
    }
}

@Composable
private fun LinePanel(line: BillLine, bill: Bill, state: UiState, vm: ScannerViewModel) {
    val me = state.server?.deviceId.orEmpty()
    Column(Modifier.padding(top = 8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        bill.batchesFor(line.lineId).forEach { batch ->
            var qty by remember(line.lineId, batch.batchNo) {
                mutableStateOf(bill.myCount(line.lineId, batch.batchNo, me)?.toString() ?: "")
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("${batch.batchNo} · exp ${batch.exp}", modifier = Modifier.weight(1f))
                OutlinedTextField(qty, { qty = it.filter(Char::isDigit).take(5) }, label = { Text("My count") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), modifier = Modifier.width(110.dp))
                TextButton(onClick = { qty.toIntOrNull()?.let { vm.setCount(line.lineId, batch.batchNo, it) } }, enabled = qty.isNotBlank()) { Text("Save") }
            }
        }
        Text("Counted on all devices: ${bill.totalCounted(line.lineId)} of ${line.orderedQty}", style = MaterialTheme.typography.bodySmall)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { vm.confirmLine(line.lineId) }) { Text(if (bill.totalCounted(line.lineId) == 0) "Not arrived" else "Confirm line") }
            ManualEntry(line, vm)
        }
    }
}

@Composable
private fun ManualEntry(line: BillLine, vm: ScannerViewModel, picture: ByteArray? = null) {
    var open by remember { mutableStateOf(false) }
    OutlinedButton(onClick = { open = true }) { Text("Type a batch") }
    if (!open) return
    var batch by remember { mutableStateOf("") }
    var exp by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = { open = false },
        title = { Text("Batch on the strip - ${line.medName}") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                StripPicture(picture, Modifier.fillMaxWidth().height(180.dp))
                OutlinedTextField(batch, { batch = it.uppercase().take(40) }, label = { Text("Batch number") }, singleLine = true)
                OutlinedTextField(exp, { exp = it.take(7) }, label = { Text("Expiry (MM/YY)") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
            }
        },
        confirmButton = {
            TextButton(onClick = { open = false; vm.manual(line.lineId, batch, exp) },
                enabled = batch.isNotBlank() && Regex("^\\d{1,2}/\\d{2,4}$").matches(exp.trim())) { Text("Add") }
        },
        dismissButton = { TextButton(onClick = { open = false }) { Text("Cancel") } },
    )
}

@Composable
private fun SummaryDialog(summary: Summary, vm: ScannerViewModel) {
    var sure by remember { mutableStateOf(false) }
    AlertDialog(
        onDismissRequest = vm::dismissSummary,
        title = { Text("This delivery") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("${summary.checked} of ${summary.lines} lines checked")
                if (summary.notChecked > 0) Text("${summary.notChecked} not checked yet", color = WARN)
                if (summary.recount > 0) Text("${summary.recount} recounted - confirm again", color = WARN)
                if (summary.undecidedScans > 0) Text("${summary.undecidedScans} scans need a decision", color = WARN)
                if (summary.short.isNotEmpty()) Text("Short: ${summary.short.joinToString()}", color = BAD)
                if (summary.over.isNotEmpty()) Text("More than billed: ${summary.over.joinToString()}", color = WARN)
                if (summary.batchDiffers.isNotEmpty()) Text("Batch differs: ${summary.batchDiffers.joinToString()}", color = WARN)
                if (summary.ready) Text("Everything is accounted for. Adding to stock makes it sellable at every counter.")
            }
        },
        confirmButton = {
            TextButton(onClick = { if (sure) vm.addToStock() else sure = true }, enabled = summary.ready) {
                Text(if (sure) "Yes, add to stock" else "Add to stock")
            }
        },
        dismissButton = { TextButton(onClick = vm::dismissSummary) { Text("Close") } },
    )
}
