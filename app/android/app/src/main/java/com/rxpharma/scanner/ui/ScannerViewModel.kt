package com.rxpharma.scanner.ui

import android.app.Application
import android.graphics.Bitmap
import android.os.Build
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.rxpharma.scanner.BuildConfig
import com.rxpharma.scanner.ScannerApp
import com.rxpharma.scanner.capture.CaptureConfig
import com.rxpharma.scanner.capture.CaptureRig
import com.rxpharma.scanner.capture.CaptureSettingsStore
import com.rxpharma.scanner.capture.SharedPrefsStore
import com.rxpharma.scanner.mat.DetectedMarker
import com.rxpharma.scanner.mat.MatFrameInfo
import com.rxpharma.scanner.mat.MatGuide
import com.rxpharma.scanner.mat.MatLayouts
import com.rxpharma.scanner.mat.MatUploadResult
import com.rxpharma.scanner.shop.Bill
import com.rxpharma.scanner.shop.BillLine
import com.rxpharma.scanner.shop.CounterResult
import com.rxpharma.scanner.shop.FLAG_TEXT
import com.rxpharma.scanner.shop.LineBatch
import com.rxpharma.scanner.shop.MatStatus
import com.rxpharma.scanner.shop.OpenBill
import com.rxpharma.scanner.shop.Outbox
import com.rxpharma.scanner.device.StripScanner
import com.rxpharma.scanner.shop.PairingQr
import com.rxpharma.scanner.shop.Proposal
import com.rxpharma.scanner.shop.QueuedScan
import com.rxpharma.scanner.shop.Receiving
import com.rxpharma.scanner.shop.SendResult
import com.rxpharma.scanner.shop.ShopApi
import com.rxpharma.scanner.shop.ShopError
import com.rxpharma.scanner.shop.ShopServer
import com.rxpharma.scanner.shop.StationMode
import com.rxpharma.scanner.shop.StationState
import com.rxpharma.scanner.shop.Summary
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.sse.EventSource
import java.time.Instant
import java.util.UUID

/** The last strip scanned on this phone, and what became of it. */
data class LastScan(
    val scanId: String,
    val receiptId: String,
    val status: String,              // sending | proposed | used | refused | unread
    val proposal: Proposal?,
    val message: String,
    val readText: String = "",
    val crop: ByteArray? = null,     // the printed text (or the whole photo when nothing was found), to look at
    val advice: String? = null,      // why the photo may have failed, and what to change
    val canAskPc: Boolean = false,   // the photo is still here to send to the shop PC
    val canReadAnyway: Boolean = false,
)

/** The counter screen's last scan: taking the photos, reading, sending, then what the shop PC made of it. */
data class CounterUi(
    val busy: Boolean = false,
    val scanId: String = "",
    val status: String = "",          // taking | sending | done | retake | refused
    val message: String = "",
    val result: CounterResult? = null,
    val note: String? = null,
)

/** The mat screen: which mat, how its photos and their reading stand. */
data class MatUi(
    val layout: String = MatLayouts.A4_6.name,
    val matId: String = "",
    val busy: Boolean = false,
    /** Set while re-shooting one slot of this mat. */
    val rescan: Int? = null,
    val attempts: Int = 0,
    /** Photos kept on this phone, not yet uploaded. */
    val waiting: Int = 0,
    val message: String? = null,
    val status: MatStatus? = null,
    val warnings: List<String> = emptyList(),
)

data class UiState(
    val server: ShopServer? = null,
    val pairingQr: PairingQr? = null,
    val bills: List<OpenBill> = emptyList(),
    val bill: Bill? = null,
    val selectedLine: String? = null,
    val reading: Boolean = false,
    val last: LastScan? = null,
    val waiting: Int = 0,
    val connection: String? = null,
    val message: String? = null,
    val summary: Summary? = null,
    val busy: Boolean = false,
    val station: StationState? = null,
    val stationOnline: Boolean = true,
    val config: CaptureConfig = CaptureConfig(),
    val counter: CounterUi = CounterUi(),
    val mat: MatUi? = null,
) {
    /** What the shop PC screen is doing (idle until it has been heard from). */
    val stationMode: StationMode get() = if (stationOnline) station?.effectiveMode ?: StationMode.IDLE else StationMode.IDLE
}

class ScannerViewModel(app: Application) : AndroidViewModel(app) {
    private val shop = app as ScannerApp
    private val receiving = Receiving(shop.api)
    private val settings = CaptureSettingsStore(SharedPrefsStore(app))
    private val _state = MutableStateFlow(UiState(server = shop.server.value, config = settings.load()))
    val state: StateFlow<UiState> = _state

    /** The camera, shared by the counter and mat screens. */
    val rig = CaptureRig(app)
    private val _matFrame = MutableStateFlow(MatFrameInfo.EMPTY)
    val matFrame: StateFlow<MatFrameInfo> = _matFrame
    @Volatile private var foreground = true
    private var stationJob: Job? = null
    private var matPollJob: Job? = null
    private var matUploadJob: Job? = null
    private val autoConfirm = mutableSetOf<String>()      // typed by the person: already their decision
    private var liveJob: Job? = null
    private var live: EventSource? = null
    private var presenceJob: Job? = null
    private var reloadJob: Job? = null
    private var lastSeq: Long? = null

    init {
        viewModelScope.launch { shop.server.collect { s -> _state.update { it.copy(server = s) } } }
        viewModelScope.launch { shop.sender.waiting.collect { n -> _state.update { it.copy(waiting = n) } } }
        viewModelScope.launch { shop.sender.problem.collect { e -> _state.update { it.copy(connection = e?.message) } } }
        viewModelScope.launch { shop.sender.results.collect { onResult(it) } }
        if (shop.server.value != null) refreshBills()
        startStationPolling()
        if (shop.matOutbox.count() > 0) startMatUploads()      // photos left from before the app was stopped
    }

    fun messageShown() = _state.update { it.copy(message = null) }

    private fun io(block: suspend () -> Unit) = viewModelScope.launch(Dispatchers.IO) {
        try {
            block()
        } catch (e: ShopError) {
            if (e.kind == ShopError.Kind.UNPAIRED) shop.unpair()
            val unreachable = e.kind == ShopError.Kind.UNREACHABLE || e.kind == ShopError.Kind.NOT_THE_SHOP
            _state.update { it.copy(busy = false, message = e.message, connection = if (unreachable) e.message else it.connection) }
        } catch (e: Exception) {
            _state.update { it.copy(busy = false, message = e.message ?: "Something went wrong.") }
        }
    }

    // ---- pairing -------------------------------------------------------------

    fun onQrText(text: String) {
        val now = _state.value
        if (now.server != null || now.pairingQr != null) return
        val qr = PairingQr.parse(text)
        _state.update { if (qr == null) it.copy(message = "That is not an RxPharma pairing code.") else it.copy(pairingQr = qr) }
    }

    fun cancelPairing() = _state.update { it.copy(pairingQr = null) }

    fun pair(owner: String, phoneName: String) {
        val qr = _state.value.pairingQr ?: return
        _state.update { it.copy(busy = true) }
        io {
            val paired = shop.api.pair(qr, phoneName.trim().ifBlank { Build.MODEL }, owner.trim())
            shop.paired(paired)
            _state.update { it.copy(pairingQr = null, busy = false, message = "Paired with ${paired.name}.") }
            refreshBills()
        }
    }

    fun unpair() {
        closeBill()
        matPollJob?.cancel()
        shop.unpair()
        _state.update { UiState(config = it.config) }
    }

    // ---- bills ---------------------------------------------------------------

    fun refreshBills() = io {
        val health = shop.api.health()
        if (BuildConfig.DEVICE_API < health.optInt("minDeviceApi", 1)) {
            _state.update { it.copy(connection = "Update the RxPharma app on this phone to work with this shop's PC.") }
            return@io
        }
        val bills = receiving.openBills()
        _state.update { it.copy(bills = bills, connection = null) }
    }

    fun openBill(receiptId: String) {
        _state.update { it.copy(busy = true, last = null, selectedLine = null, summary = null) }
        io {
            loadBill(receiptId)
            _state.update { it.copy(busy = false) }
            startLive(receiptId)
            startPresence(receiptId)
        }
    }

    fun closeBill() {
        val bill = _state.value.bill ?: return
        liveJob?.cancel(); live?.cancel(); live = null
        presenceJob?.cancel()
        viewModelScope.launch(Dispatchers.IO) {
            runCatching { receiving.leaving(bill.receiptId) }
        }
        _state.update { it.copy(bill = null, last = null, summary = null, selectedLine = null) }
        lastPhoto = null; photoScanId = null; photoReceiptId = null
        refreshBills()
    }

    private fun loadBill(receiptId: String) {
        val bill = receiving.bill(receiptId) ?: throw ShopError(ShopError.Kind.FAILED, "This bill is no longer open.")
        if (_state.value.bill != null && _state.value.bill?.receiptId != receiptId) return   // the person moved on
        _state.update { it.copy(bill = bill) }
    }

    private fun scheduleReload(receiptId: String) {
        reloadJob?.cancel()
        reloadJob = viewModelScope.launch(Dispatchers.IO) {
            delay(300)
            if (_state.value.bill?.receiptId == receiptId) runCatching { loadBill(receiptId) }
        }
    }

    /** Whatever another phone or PC records on this bill shows here within a moment. */
    private fun startLive(receiptId: String) {
        liveJob?.cancel()
        liveJob = viewModelScope.launch(Dispatchers.IO) {
            while (isActive && _state.value.bill?.receiptId == receiptId) {
                val ended = CompletableDeferred<Unit>()
                val source = runCatching {
                    shop.api.events(listOf("receipt:$receiptId"), lastSeq, ShopApi.listener(
                        onChange = { _, seq -> seq?.let { lastSeq = it }; scheduleReload(receiptId) },
                        onFailure = { ended.complete(Unit) },
                    ))
                }.getOrNull()
                live = source
                if (source == null) {
                    delay(5_000); continue
                }
                ended.await()
                source.cancel()
                scheduleReload(receiptId)            // catch up on anything missed while reconnecting
                delay(3_000)
            }
        }
    }

    /** Tell the PC who is on this bill, which line, and how many scans are not sent yet. */
    private fun startPresence(receiptId: String) {
        presenceJob?.cancel()
        presenceJob = viewModelScope.launch(Dispatchers.IO) {
            while (isActive) {
                runCatching { receiving.here(receiptId, _state.value.selectedLine.orEmpty(), shop.outbox.count(receiptId)) }
                delay(10_000)
            }
        }
    }

    fun selectLine(lineId: String?) = _state.update { it.copy(selectedLine = if (it.selectedLine == lineId) null else lineId) }

    // ---- scanning ------------------------------------------------------------

    fun cameraError(message: String) = _state.update { it.copy(reading = false, message = message) }

    private var lastPhoto: Bitmap? = null            // kept only so the shop PC can be asked to read it
    private var photoReceiptId: String? = null
    private var photoScanId: String? = null

    private fun queueIsFull(): Boolean {
        if (!shop.outbox.isFull()) return false
        shop.feedback.bad()
        _state.update { it.copy(message = "${Outbox.MAX_QUEUED} scans are waiting to send. Get back in range of the shop PC, then carry on.") }
        return true
    }

    /** A photo was taken. It belongs to the bill open NOW, whatever is opened next. */
    fun onPhoto(photo: Bitmap) = scanPhoto(photo, force = false)

    /** The photo looked poor and was not read; the person wants to try anyway. */
    fun readAnyway() {
        val photo = lastPhoto ?: return
        if (_state.value.bill?.receiptId != photoReceiptId) return
        scanPhoto(photo, force = true)
    }

    private fun scanPhoto(photo: Bitmap, force: Boolean) {
        val bill = _state.value.bill ?: return
        if (queueIsFull()) return
        val receiptId = bill.receiptId
        val hint = _state.value.selectedLine.orEmpty()
        lastPhoto = photo; photoReceiptId = receiptId; photoScanId = null
        _state.update { it.copy(reading = true, last = null) }
        viewModelScope.launch {
            val reading = try {
                shop.scanner.read(photo, force)
            } catch (e: Throwable) {
                _state.update { it.copy(reading = false, message = "This phone could not read the photo: ${e.message}") }
                shop.feedback.bad()
                return@launch
            }
            if (reading.skipped || reading.text.isBlank()) {
                val advice = reading.quality?.advice() ?: "Hold the strip flat, 10-15 cm away, with the printing filling the picture."
                val preview = shop.scanner.jpeg(photo, PREVIEW_LIMIT, StripScanner.CROP_SIDE)
                _state.update {
                    it.copy(reading = false, last = LastScan("", receiptId, "unread", null,
                        if (reading.skipped) "This photo is too poor to read." else "Nothing could be read.",
                        crop = preview, advice = advice, canAskPc = true, canReadAnyway = reading.skipped))
                }
                shop.feedback.bad()
                return@launch
            }
            val scan = QueuedScan(
                scanId = UUID.randomUUID().toString(), receiptId = receiptId, text = reading.text,
                readerVersion = shop.scanner.version, takenAt = Instant.now().toString(), lineHint = hint, crop = reading.crop,
            )
            withContext(Dispatchers.IO) { shop.outbox.add(scan) }
            photoScanId = scan.scanId
            shop.sender.wake()
            _state.update { it.copy(reading = false, last = LastScan(scan.scanId, receiptId, "sending", null, "Read in ${reading.millis} ms - sending to the shop PC")) }
        }
    }

    /** Last step of the ladder: the shop PC reads the photo (only if some PC there can). */
    fun askPcToRead() {
        val photo = lastPhoto ?: return
        val bill = _state.value.bill ?: return
        if (bill.receiptId != photoReceiptId) {
            _state.update { it.copy(message = "That photo was taken for another bill. Scan the strip again.") }
            return
        }
        if (queueIsFull()) return
        val hint = _state.value.selectedLine.orEmpty()
        _state.update { it.copy(reading = true) }
        viewModelScope.launch {
            val jpeg = shop.scanner.jpeg(photo)
            if (jpeg == null) {
                _state.update { it.copy(reading = false, message = "The photo is too large to send. Scan the strip again.") }
                return@launch
            }
            val scan = QueuedScan(
                scanId = UUID.randomUUID().toString(), receiptId = bill.receiptId, text = "",
                readerVersion = shop.scanner.version, takenAt = Instant.now().toString(), lineHint = hint, photo = jpeg,
            )
            withContext(Dispatchers.IO) { shop.outbox.add(scan) }
            photoScanId = scan.scanId
            shop.sender.wake()
            _state.update { it.copy(reading = false, last = LastScan(scan.scanId, bill.receiptId, "sending", null, "Sent the photo - the shop PC is reading it")) }
        }
    }

    /** The person picked the line and typed the batch (the strip could not be read). */
    fun manual(lineId: String, batchNo: String, exp: String) {
        val bill = _state.value.bill ?: return
        if (queueIsFull()) return
        val scan = QueuedScan(
            scanId = UUID.randomUUID().toString(), receiptId = bill.receiptId, text = "", readerVersion = "manual",
            takenAt = Instant.now().toString(), lineHint = lineId, manual = true, batchNo = batchNo.trim(), exp = exp.trim(),
        )
        synchronized(autoConfirm) { autoConfirm += scan.scanId }
        _state.update { it.copy(last = null) }
        viewModelScope.launch(Dispatchers.IO) {
            shop.outbox.add(scan)
            shop.sender.wake()
        }
    }

    /** A billed batch picked as big buttons: it is the batch on the strip. */
    fun useBilled(line: BillLine, batch: LineBatch) {
        val last = _state.value.last
        if (last != null && last.scanId.isNotBlank() && last.status == "proposed") {
            useScan(last.scanId, line.lineId, batch.batchNo, batch.exp, batch.mrp)
        } else {
            manual(line.lineId, batch.batchNo, batch.exp)
        }
    }

    private fun onResult(result: SendResult) {
        val bill = _state.value.bill
        when (result) {
            is SendResult.Station -> onStationResult(result)
            is SendResult.Proposed -> {
                val p = result.proposal
                val typed = synchronized(autoConfirm) { autoConfirm.remove(result.scan.scanId) }
                if (typed) {
                    useScan(result.scan.scanId, p.lineId, p.batchNo, p.exp, p.mrp)
                    return
                }
                if (bill?.receiptId != result.scan.receiptId) return
                val askPc = result.scan.scanId == photoScanId && !result.scan.hasPhoto && lastPhoto != null
                _state.update {
                    it.copy(last = LastScan(result.scan.scanId, result.scan.receiptId, "proposed", p, describe(p, bill),
                        readText = result.scan.text, crop = result.scan.crop, canAskPc = askPc))
                }
                when (p.verdict) {
                    "match" -> shop.feedback.good()
                    "check", "ambiguous", "manual" -> shop.feedback.check()
                    else -> shop.feedback.bad()
                }
                scheduleReload(bill.receiptId)
            }
            is SendResult.Refused -> {
                if (result.scan.isStation) {
                    onStationRefused(result)
                    return
                }
                if (result.scan.receiptId != bill?.receiptId) return
                val photoScan = result.scan.hasPhoto
                _state.update {
                    it.copy(last = LastScan(result.scan.scanId, result.scan.receiptId, if (photoScan) "unread" else "refused", null,
                        result.message, crop = if (photoScan) result.scan.photo else null))
                }
                shop.feedback.bad()
            }
        }
    }

    fun useScan(scanId: String, lineId: String, batchNo: String, exp: String, mrp: Long) = io {
        val bill = _state.value.bill ?: return@io
        receiving.confirmScan(bill.receiptId, scanId, lineId, batchNo, exp, mrp)
        _state.update { s -> s.copy(selectedLine = lineId, last = s.last?.takeIf { it.scanId == scanId }?.copy(status = "used") ?: s.last) }
        loadBill(bill.receiptId)
    }

    fun discardScan(scanId: String) = io {
        val bill = _state.value.bill ?: return@io
        receiving.discardScan(bill.receiptId, scanId)
        _state.update { s -> s.copy(last = s.last?.takeUnless { it.scanId == scanId }) }
        loadBill(bill.receiptId)
    }

    // ---- counting and checking -----------------------------------------------

    fun setCount(lineId: String, batchNo: String, qty: Int) = io {
        val bill = _state.value.bill ?: return@io
        receiving.setCount(bill.receiptId, lineId, batchNo, qty)
        loadBill(bill.receiptId)
    }

    fun confirmLine(lineId: String) = io {
        val bill = _state.value.bill ?: return@io
        val line = bill.line(lineId) ?: return@io
        try {
            val r = receiving.confirmLine(bill.receiptId, lineId, line.version)
            _state.update { it.copy(message = "Checked ${line.medName}: ${r.optInt("receivedQty")} received.") }
        } catch (e: ShopError) {
            if (e.code != "STALE_VERSION") throw e
            _state.update { it.copy(message = "${line.medName} was changed on another device. Look at the counts and confirm again.") }
        }
        loadBill(bill.receiptId)
    }

    fun loadSummary() = io {
        val bill = _state.value.bill ?: return@io
        val summary = receiving.summary(bill.receiptId) ?: return@io
        _state.update { it.copy(summary = summary) }
    }

    fun dismissSummary() = _state.update { it.copy(summary = null) }

    fun addToStock() = io {
        val bill = _state.value.bill ?: return@io
        receiving.acceptGoods(bill.receiptId, bill.version)
        _state.update { it.copy(message = "${bill.invoiceNo} added to stock.", summary = null) }
        withContext(Dispatchers.Main) { closeBill() }
    }

    // ---- station: what the shop PC is doing -----------------------------------

    /** The app is on screen (true) or not: the station is only polled while it is. */
    fun setForeground(on: Boolean) {
        foreground = on
        if (!on || shop.server.value == null) return
        viewModelScope.launch(Dispatchers.IO) { pollStation() }
        if (shop.matOutbox.count() > 0) startMatUploads()
        shop.sender.wake()
    }

    private fun startStationPolling() {
        stationJob?.cancel()
        stationJob = viewModelScope.launch(Dispatchers.IO) {
            while (isActive) {
                if (foreground && shop.server.value != null) pollStation()
                delay(STATION_POLL_MS)
            }
        }
    }

    private fun pollStation() {
        try {
            val station = shop.api.currentStation()
            _state.update { onStation(it, station) }
        } catch (e: ShopError) {
            if (e.kind == ShopError.Kind.UNPAIRED) shop.unpair()
            _state.update { it.copy(stationOnline = false) }
        } catch (e: Exception) {
            _state.update { it.copy(stationOnline = false) }
        }
    }

    fun updateConfig(change: (CaptureConfig) -> CaptureConfig) {
        val next = change(_state.value.config)
        settings.save(next)
        _state.update { it.copy(config = next) }
    }

    /** The volume-down key is the trigger on the counter and mat screens; true when it was used. */
    fun onVolumeDown(): Boolean {
        val s = _state.value
        return when {
            s.server == null -> false
            s.mat != null -> { matShoot(); true }
            s.stationMode == StationMode.COUNTER -> { counterShoot(); true }
            else -> false
        }
    }

    // ---- counter mode ----------------------------------------------------------

    fun dismissCounter() = _state.update { it.copy(counter = CounterUi()) }

    /**
     * Point and trigger: a burst, the best photo read on this phone, and the text sent to the station. Only when the
     * phone could not read it does the photo go instead, for the shop PC to read. The scan is queued first, so
     * a dropped connection loses nothing and a repeat never counts twice.
     */
    fun counterShoot() {
        val st = _state.value
        if (st.stationMode != StationMode.COUNTER || st.counter.busy || st.mat != null) return
        if (!rig.ready) {
            _state.update { it.copy(message = "The camera is not ready yet.") }
            return
        }
        if (queueIsFull()) return
        val config = st.config
        _state.update { it.copy(counter = CounterUi(busy = true, status = "taking", message = "Hold still...")) }
        viewModelScope.launch {
            try {
                val burst = rig.burst(config.burst, config.torch)
                _state.update { it.copy(counter = it.counter.copy(message = "Reading...")) }
                val bitmap = withContext(Dispatchers.Default) { burst.best.bitmap() }
                val reading = shop.scanner.read(bitmap)
                if (reading.skipped) {
                    shop.feedback.bad()
                    val advice = StationText.retake(reading.quality?.advice(), burst.allGlared)
                    _state.update { it.copy(counter = CounterUi(status = "retake", message = "This photo is too poor to read.", note = advice)) }
                    return@launch
                }
                val photo = if (reading.text.isBlank()) shop.scanner.jpeg(bitmap) else null
                if (reading.text.isBlank() && photo == null) {
                    shop.feedback.bad()
                    _state.update { it.copy(counter = CounterUi(status = "retake", message = "Nothing could be read.", note = "Try again, closer to the strip.")) }
                    return@launch
                }
                val meta = burst.meta(config, BuildConfig.VERSION_NAME, stripsPerPhoto = 1, reader = if (photo != null) "pc" else "phone")
                val scan = QueuedScan(
                    scanId = UUID.randomUUID().toString(), receiptId = "", text = reading.text, readerVersion = shop.scanner.version,
                    takenAt = Instant.now().toString(), photo = photo, target = QueuedScan.TARGET_STATION, meta = meta.toJson().toString(),
                )
                withContext(Dispatchers.IO) { shop.outbox.add(scan) }
                shop.sender.wake()
                _state.update {
                    it.copy(counter = CounterUi(
                        scanId = scan.scanId, status = "sending",
                        message = if (photo != null) "Sent the photo - the shop PC is reading it" else "Read in ${reading.millis} ms - sending",
                        note = if (burst.allGlared) StationText.GLARE_NOTE else null,
                    ))
                }
            } catch (e: Throwable) {
                shop.feedback.bad()
                _state.update { it.copy(counter = CounterUi(status = "retake", message = e.message ?: "The camera could not take the photo.")) }
            }
        }
    }

    private fun onStationResult(result: SendResult.Station) {
        val answer = result.answer
        val counter = answer.counter
        if (answer.mode == "counter" && counter != null) {
            when (counter.outcome) {
                CounterResult.Outcome.CONFIDENT -> shop.feedback.good()
                CounterResult.Outcome.CHECK -> shop.feedback.check()
                CounterResult.Outcome.UNMATCHED -> shop.feedback.bad()
            }
            _state.update {
                it.copy(counter = CounterUi(scanId = result.scan.scanId, status = "done", message = counter.summary(), result = counter,
                    note = if (answer.duplicate) "Already sent - not counted twice." else null))
            }
        } else {
            shop.feedback.good()      // the station moved to a bill while this was in flight: it was recorded there
            _state.update {
                it.copy(counter = CounterUi(scanId = result.scan.scanId, status = "done", message = "Recorded on the bill - check it on the PC."))
            }
        }
    }

    private fun onStationRefused(result: SendResult.Refused) {
        shop.feedback.bad()
        _state.update { it.copy(counter = CounterUi(scanId = result.scan.scanId, status = "refused", message = result.message)) }
    }

    // ---- receiving: the mat ---------------------------------------------------

    fun openMat() {
        val st = _state.value
        if (st.stationMode != StationMode.RECEIVING) {
            _state.update { it.copy(message = StationText.NOT_RECEIVING) }
            return
        }
        _matFrame.value = MatFrameInfo.EMPTY
        _state.update { it.copy(mat = MatUi(matId = newMatId(), waiting = shop.matOutbox.count())) }
        if (shop.matOutbox.count() > 0) startMatUploads()
    }

    fun closeMat() {
        matPollJob?.cancel()
        _matFrame.value = MatFrameInfo.EMPTY
        _state.update { it.copy(mat = null) }
    }

    fun setMatLayout(name: String) {
        if (MatLayouts.byName(name) == null) return
        matPollJob?.cancel()
        _matFrame.value = MatFrameInfo.EMPTY
        _state.update { it.copy(mat = MatUi(layout = name, matId = newMatId(), waiting = shop.matOutbox.count())) }
    }

    /** A new sheet: a new mat id, the old slots forgotten. */
    fun newMat() = setMatLayout(_state.value.mat?.layout ?: MatLayouts.A4_6.name)

    fun startRescan(slot: Int) = _state.update { s -> s.copy(mat = s.mat?.copy(rescan = slot, message = "Put the strip back in slot $slot, then take the photo.")) }

    fun cancelRescan() = _state.update { s -> s.copy(mat = s.mat?.copy(rescan = null, message = null)) }

    /** Markers seen in a preview frame (already upright): the guide and slot overlay follow them. */
    fun onMatFrame(markers: List<DetectedMarker>, width: Int, height: Int) {
        val layout = MatLayouts.byName(_state.value.mat?.layout ?: return) ?: return
        val still = rig.stillLongSide()
        val scale = if (still > 0) still.toDouble() / maxOf(width, height) else 1.0
        _matFrame.value = MatFrameInfo(MatGuide.assess(markers, layout, width, height, scale), MatGuide.overlay(markers, layout), width, height)
    }

    /**
     * Take the whole mat at the biggest size the camera makes and queue it for upload. The photo is kept in the
     * app's cache until the shop PC has it. A rescan sends the same mat id with `only=<slot>`.
     */
    fun matShoot() {
        val st = _state.value
        val mat = st.mat ?: return
        if (mat.busy) return
        if (st.stationMode != StationMode.RECEIVING) {
            _state.update { it.copy(mat = mat.copy(message = StationText.NOT_RECEIVING)) }
            return
        }
        if (!rig.ready) {
            _state.update { it.copy(mat = mat.copy(message = "The camera is not ready yet.")) }
            return
        }
        val layout = MatLayouts.byName(mat.layout) ?: return
        val config = st.config
        _state.update { it.copy(mat = mat.copy(busy = true, message = "Hold still...")) }
        viewModelScope.launch {
            try {
                val burst = rig.burst(MAT_BURST, config.torch, highRes = true)
                val attempt = mat.attempts + 1
                val only = mat.rescan?.let { listOf(it) }.orEmpty()
                val meta = burst.meta(config, BuildConfig.VERSION_NAME, stripsPerPhoto = layout.slots, slot = mat.rescan ?: 0, attempt = attempt, reader = "pc")
                withContext(Dispatchers.IO) { shop.matOutbox.add(mat.matId, mat.layout, only, meta.toJson().toString(), burst.best.jpeg) }
                _state.update { s ->
                    s.copy(mat = s.mat?.takeIf { it.matId == mat.matId }?.copy(
                        busy = false, attempts = attempt, rescan = null, waiting = shop.matOutbox.count(),
                        message = (if (burst.allGlared) StationText.GLARE_NOTE + " " else "") + "Photo taken - sending...",
                    ) ?: s.mat)
                }
                startMatUploads()
            } catch (e: Throwable) {
                shop.feedback.bad()
                _state.update { s -> s.copy(mat = s.mat?.copy(busy = false, message = e.message ?: "The camera could not take the photo.")) }
            }
        }
    }

    private fun startMatUploads() {
        if (matUploadJob?.isActive == true) return
        matUploadJob = viewModelScope.launch(Dispatchers.IO) {
            var pause = 3_000L
            while (isActive && shop.matOutbox.count() > 0) {
                val error = shop.matUploader.sendAll { onMatUpload(it) }
                _state.update { s -> s.copy(mat = s.mat?.copy(waiting = shop.matOutbox.count())) }
                if (error == null) break
                if (error.kind == ShopError.Kind.UNPAIRED) {
                    shop.unpair()
                    break
                }
                val text = StationText.uploadWaiting(error, shop.matOutbox.count())
                _state.update { s -> s.copy(mat = s.mat?.copy(message = text)) }
                delay(pause)
                pause = minOf(pause * 2, 20_000L)
            }
        }
    }

    private fun onMatUpload(result: MatUploadResult) {
        val isCurrent = _state.value.mat?.matId == result.pending.matId
        when (result) {
            is MatUploadResult.Accepted -> {
                shop.feedback.good()
                if (!isCurrent) return
                val a = result.answer
                _state.update { s ->
                    s.copy(mat = s.mat?.copy(message = StationText.accepted(a.found.size, a.textPx), warnings = a.warnings))
                }
                startMatPolling(result.pending.matId)
            }
            is MatUploadResult.Refused -> {
                shop.feedback.bad()
                if (!isCurrent) return
                _state.update { s -> s.copy(mat = s.mat?.copy(message = StationText.refused(result.message, result.markers, result.found))) }
            }
        }
    }

    /** Follows the reading of a mat about once a second until the shop PC says it is done. */
    private fun startMatPolling(matId: String) {
        matPollJob?.cancel()
        matPollJob = viewModelScope.launch(Dispatchers.IO) {
            val deadline = System.currentTimeMillis() + MAT_POLL_LIMIT_MS
            while (isActive && System.currentTimeMillis() < deadline && _state.value.mat?.matId == matId) {
                try {
                    val status = shop.api.mat(matId)
                    _state.update { s -> if (s.mat?.matId == matId) s.copy(mat = s.mat.copy(status = status, warnings = status.warnings)) else s }
                    if (status.done) break
                } catch (e: ShopError) {
                    if (e.kind == ShopError.Kind.UNPAIRED) {
                        shop.unpair()
                        break
                    }
                }
                delay(MAT_POLL_MS)
            }
        }
    }

    private fun newMatId(): String = UUID.randomUUID().toString()

    override fun onCleared() {
        liveJob?.cancel(); live?.cancel(); presenceJob?.cancel(); stationJob?.cancel(); matPollJob?.cancel(); matUploadJob?.cancel()
        super.onCleared()
    }

    companion object {
        private const val PREVIEW_LIMIT = 300 * 1024
        private const val STATION_POLL_MS = 3_000L
        private const val MAT_POLL_MS = 1_000L
        private const val MAT_POLL_LIMIT_MS = 3 * 60_000L
        private const val MAT_BURST = 2

        /** The station state just heard, applied: leaving receiving closes the mat screen, entering counter likewise. */
        fun onStation(state: UiState, station: StationState): UiState {
            var next = state.copy(station = station, stationOnline = true)
            val mode = station.effectiveMode
            if (mode == StationMode.COUNTER && next.mat != null) next = next.copy(mat = null)
            if (mode != StationMode.COUNTER && state.station?.effectiveMode == StationMode.COUNTER) next = next.copy(counter = CounterUi())
            return next
        }

        fun describe(p: Proposal, bill: Bill): String {
            val line = bill.line(p.lineId)
            val name = line?.medName ?: p.medName.ifBlank { "This strip" }
            val read = listOfNotNull(p.batchNo.takeIf { it.isNotBlank() }?.let { "batch $it" },
                p.exp.takeIf { it.isNotBlank() }?.let { "exp $it" }).joinToString(" · ")
            val flags = p.flags.mapNotNull { FLAG_TEXT[it] }.joinToString(", ")
            return when (p.verdict) {
                "match" -> "$name · $read - matches the bill"
                "check" -> "$name · $read - check: $flags"
                "manual" -> "$name · $read - typed"
                "ambiguous" -> "${p.medName.ifBlank { "This strip" }} · $read - which line is it?"
                "not_on_bill" -> "${p.medName.ifBlank { "This strip" }} is not on this bill" +
                    (p.elsewhere?.let { " - it is on ${it.invoiceNo} from ${it.distributor}" } ?: "")
                else -> "The batch could not be read - type it on the line"
            }
        }
    }
}
