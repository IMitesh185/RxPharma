package com.rxpharma.scanner.ui

import android.app.Application
import android.content.Context
import android.os.Build
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.rxpharma.scanner.ScannerApp
import com.rxpharma.scanner.device.Dictation
import com.rxpharma.scanner.device.DictationListener
import com.rxpharma.scanner.shop.DictationError
import com.rxpharma.scanner.shop.OutboxSender
import com.rxpharma.scanner.shop.PairingQr
import com.rxpharma.scanner.shop.PrescriptionRules
import com.rxpharma.scanner.shop.QueuedPrescription
import com.rxpharma.scanner.shop.SendResult
import com.rxpharma.scanner.shop.ShopError
import com.rxpharma.scanner.shop.ShopServer
import com.rxpharma.scanner.shop.StationState
import com.rxpharma.scanner.shop.VoiceLang
import com.rxpharma.scanner.shop.VoiceRules
import com.rxpharma.scanner.shop.VoiceText
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.time.Instant

/** Where the person is in attaching one prescription photo. */
enum class Step { CAMERA, CHECK, SENDING, DONE }

enum class OutcomeKind { ATTACHED, SAVED, REFUSED }

data class Outcome(val kind: OutcomeKind, val text: String)

/** The prescription screen: the photo, what the person typed, and how it ended. */
data class PrescriptionUi(
    val step: Step = Step.CAMERA,
    /** Minted when the photo is taken and kept for every retry of that photo. */
    val id: String = "",
    val photo: ByteArray? = null,
    val takenAt: String = "",
    val billNo: String = "",
    val note: String = "",
    /** The shutter was pressed and the photo is being made ready. */
    val working: Boolean = false,
    val problem: String? = null,
    val outcome: Outcome? = null,
)

/** The voice card: what is being heard, what was last sent to the shop PC, and anything the person must fix. */
data class VoiceUi(
    val lang: VoiceLang = VoiceLang.HINDI,
    val listening: Boolean = false,
    /** The words so far, while speaking. */
    val partial: String = "",
    val sending: Boolean = false,
    /** The words last sent to the shop PC, so the person can see what it was given. */
    val last: String? = null,
    val note: String? = null,
    val problem: String? = null,
)

data class UiState(
    val server: ShopServer? = null,
    val pairingQr: PairingQr? = null,
    val station: StationState? = null,
    val stationOnline: Boolean = true,
    val waiting: Int = 0,
    val connection: String? = null,
    val message: String? = null,
    val busy: Boolean = false,
    val prescription: PrescriptionUi? = null,
    val voice: VoiceUi = VoiceUi(),
) {
    /** The sale the PC screen is on now; "" when it is not at a counter sale (or cannot be reached). */
    val saleId: String get() = if (stationOnline) station?.currentSaleId.orEmpty() else ""
}

class MainViewModel(app: Application) : AndroidViewModel(app) {
    private val shop = app as ScannerApp
    private val prefs = app.getSharedPreferences("voice", Context.MODE_PRIVATE)
    private val _state = MutableStateFlow(UiState(server = shop.server.value, voice = VoiceUi(lang = VoiceLang.of(prefs.getString("lang", null)))))
    val state: StateFlow<UiState> = _state

    @Volatile private var foreground = true
    private var stationJob: Job? = null

    private val dictation = Dictation(app, object : DictationListener {
        override fun onListening() = voice { it.copy(listening = true, partial = "", problem = null, note = null) }
        override fun onPartial(text: String) = voice { it.copy(partial = text) }
        override fun onReadings(readings: List<String>) = sendHeard(readings)
        override fun onFailed(error: DictationError) = voice { it.copy(listening = false, partial = "", problem = error.message) }
    })

    init {
        viewModelScope.launch { shop.server.collect { s -> _state.update { if (s == null) it.copy(server = null, prescription = null) else it.copy(server = s) } } }
        viewModelScope.launch { shop.sender.waiting.collect { n -> _state.update { it.copy(waiting = n) } } }
        viewModelScope.launch { shop.sender.problem.collect { e -> _state.update { it.copy(connection = e?.message) } } }
        viewModelScope.launch { shop.sender.results.collect { r -> _state.update { it.copy(message = PrescriptionText.late(r)) } } }
        startStationPolling()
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
        }
    }

    fun unpair() {
        shop.unpair()
        _state.update { UiState() }
    }

    // ---- station: what the shop PC is doing ------------------------------------

    /** The app is on screen (true) or not: the station is only polled while it is. */
    fun setForeground(on: Boolean) {
        foreground = on
        if (!on || shop.server.value == null) return
        viewModelScope.launch(Dispatchers.IO) { pollStation() }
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
            _state.update { it.copy(station = station, stationOnline = true) }
        } catch (e: ShopError) {
            if (e.kind == ShopError.Kind.UNPAIRED) shop.unpair()
            _state.update { it.copy(stationOnline = false) }
        } catch (e: Exception) {
            _state.update { it.copy(stationOnline = false) }
        }
    }

    // ---- voice: this phone as the microphone -------------------------------------

    private fun voice(change: (VoiceUi) -> VoiceUi) = _state.update { it.copy(voice = change(it.voice)) }

    fun setVoiceLang(lang: VoiceLang) {
        prefs.edit().putString("lang", lang.tag).apply()
        voice { it.copy(lang = lang, problem = null) }
    }

    /** The button went down: start listening. */
    fun voiceStart() {
        if (shop.server.value == null || _state.value.voice.sending) return
        voice { it.copy(listening = true, partial = "", problem = null, note = null) }
        dictation.start(_state.value.voice.lang)
    }

    /** The button was let go: finish what was heard. The result arrives through the listener. */
    fun voiceStop() = dictation.stop()

    fun voiceDenied() = voice { it.copy(listening = false, problem = DictationError.NO_PERMISSION.message) }

    fun voiceAvailable(): Boolean = dictation.available()

    /** Send what was heard to the shop PC to confirm. Live only: nothing is kept to send later. */
    private fun sendHeard(readings: List<String>) {
        val heard = VoiceRules.heard(_state.value.voice.lang, readings)
        if (heard == null) {
            voice { it.copy(listening = false, partial = "", problem = DictationError.NO_SPEECH.message) }
            return
        }
        voice { it.copy(listening = false, partial = "", sending = true, last = VoiceText.heard(heard), problem = null, note = null) }
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val answer = shop.api.sendHeard(heard)
                voice { it.copy(sending = false, note = if (answer.accepted) VoiceText.SENT else null,
                    problem = if (answer.accepted) null else "The shop PC did not take that.") }
            } catch (e: ShopError) {
                if (e.kind == ShopError.Kind.UNPAIRED) shop.unpair()
                voice { it.copy(sending = false, problem = e.message) }
            } catch (e: Exception) {
                voice { it.copy(sending = false, problem = e.message ?: "Something went wrong.") }
            }
        }
    }

    // ---- prescription ----------------------------------------------------------

    fun openPrescription() {
        if (shop.outbox.isFull()) {
            _state.update { it.copy(message = PrescriptionText.QUEUE_FULL) }
            return
        }
        _state.update { it.copy(prescription = PrescriptionUi()) }
    }

    fun closePrescription() = _state.update { it.copy(prescription = null) }

    fun shutterPressed() = editPrescription { it.copy(working = true, problem = null) }

    fun photoTaken(jpeg: ByteArray) = editPrescription {
        it.copy(step = Step.CHECK, id = PrescriptionRules.newId(), photo = jpeg, takenAt = Instant.now().toString(), working = false, problem = null)
    }

    fun photoFailed(message: String) = editPrescription { it.copy(working = false, problem = message) }

    fun retake() = editPrescription { it.copy(step = Step.CAMERA, photo = null, id = "", outcome = null, problem = null) }

    /** After a refusal: back to the photo, to fix the bill number and send again. */
    fun tryAgain() = editPrescription { it.copy(step = Step.CHECK, outcome = null, problem = null) }

    fun setBillNo(value: String) = editPrescription { it.copy(billNo = value.take(BILL_NO_MAX), problem = null) }

    fun setNote(value: String) = editPrescription { it.copy(note = value.take(PrescriptionRules.NOTE_MAX)) }

    private fun editPrescription(change: (PrescriptionUi) -> PrescriptionUi) =
        _state.update { s -> s.prescription?.let { s.copy(prescription = change(it)) } ?: s }

    /**
     * Attach the photo to the bill the PC is on now (or the bill number typed). It is saved on this phone
     * first with its id, so a dropped Wi-Fi loses nothing and a retry is the same photo, never a second one.
     */
    fun attach() {
        val now = _state.value
        val p = now.prescription ?: return
        val photo = p.photo ?: return
        if (p.step != Step.CHECK) return
        val saleId = now.saleId
        val billNo = p.billNo.trim()
        PrescriptionRules.problem(saleId, billNo)?.let { problem ->
            editPrescription { it.copy(problem = problem) }
            return
        }
        editPrescription { it.copy(step = Step.SENDING, problem = null) }
        val item = QueuedPrescription(p.id, saleId, billNo, p.takenAt, PrescriptionRules.cleanNote(p.note), photo)
        viewModelScope.launch(Dispatchers.IO) {
            try {
                shop.outbox.add(item)
                var mine: SendResult? = null
                val error = OutboxSender(shop.outbox, shop.api).sendAll { r ->
                    if (r.item.prescriptionId == item.prescriptionId) mine = r else shop.sender.results.tryEmit(r)
                }
                shop.sender.refresh()
                val outcome = when (val r = mine) {
                    is SendResult.Attached -> Outcome(OutcomeKind.ATTACHED, PrescriptionText.attached(r.answer.billNo.ifBlank { billNo }))
                    is SendResult.Refused -> Outcome(OutcomeKind.REFUSED, PrescriptionText.refused(r.message))
                    else -> {
                        if (error?.kind == ShopError.Kind.UNPAIRED) {
                            shop.unpair()
                            Outcome(OutcomeKind.SAVED, PrescriptionText.SAVED_UNPAIRED)
                        } else {
                            shop.sender.wake()
                            Outcome(OutcomeKind.SAVED, PrescriptionText.SAVED)
                        }
                    }
                }
                editPrescription { it.copy(step = Step.DONE, outcome = outcome) }
            } catch (e: Exception) {
                editPrescription { it.copy(step = Step.CHECK, problem = "The photo could not be saved on this phone. ${e.message.orEmpty()}".trim()) }
            }
        }
    }

    override fun onCleared() {
        stationJob?.cancel()
        dictation.cancel()
        super.onCleared()
    }

    companion object {
        private const val STATION_POLL_MS = 3_000L
        private const val BILL_NO_MAX = 40
    }
}

/** The words the prescription screens use, kept apart from the screens so they can be tested. */
object PrescriptionText {
    const val SAVED = "Saved. It will be sent when the shop PC is reachable."
    const val SAVED_UNPAIRED = "Saved, but this phone is no longer paired with the shop. Pair it again to send."
    const val QUEUE_FULL = "Too many photos are waiting to be sent. Get in range of the shop PC first."
    const val ON_BILL = "The shop PC is on a bill. The photo will be attached to it."

    fun attached(billNo: String): String = if (billNo.isBlank()) "Attached to the bill." else "Attached to bill $billNo."

    fun refused(message: String): String = "Not attached. $message"

    /** A photo that was saved earlier reached the shop PC (or was refused) while the person was elsewhere. */
    fun late(result: SendResult): String = when (result) {
        is SendResult.Attached -> attached(result.answer.billNo)
        is SendResult.Refused -> refused(result.message)
    }

    /** What the check screen says about the bill. */
    fun billHint(saleId: String): String = if (saleId.isNotBlank()) ON_BILL else PrescriptionRules.NEED_BILL

    fun waiting(count: Int): String =
        if (count == 1) "1 prescription photo is waiting to be sent" else "$count prescription photos are waiting to be sent"
}
