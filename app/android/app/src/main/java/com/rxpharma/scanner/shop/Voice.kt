package com.rxpharma.scanner.shop

import android.speech.SpeechRecognizer
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/** The languages the counter is spoken in. [tag] is what the speech service and the shop PC both call them. */
enum class VoiceLang(val tag: String, val label: String) {
    HINDI("hi-IN", "Hindi"), MARATHI("mr-IN", "Marathi"), ENGLISH("en-IN", "English");

    companion object {
        fun of(tag: String?): VoiceLang = entries.firstOrNull { it.tag == tag } ?: HINDI
    }
}

/**
 * What the speech service heard: the words, and its other readings of the same sound (a speech service gives
 * several, best first). The shop PC tries each against the stock and keeps the one that fits best, so a reading the
 * service ranked second can still win. [utteranceId] stays the same for every retry of one utterance.
 */
data class Heard(val utteranceId: String, val text: String, val lang: VoiceLang, val alternatives: List<String>) {
    fun body(): JSONObject = JSONObject()
        .put("utteranceId", utteranceId).put("text", text).put("lang", lang.tag)
        .put("alternatives", JSONArray(alternatives))
}

/** The shop PC's answer: "queued", or "duplicate" when it already had this utterance. */
data class HeardAnswer(val state: String) {
    val accepted: Boolean get() = state == "queued" || state == "duplicate"
}

object VoiceRules {
    const val TEXT_MAX = 300
    const val ALTERNATIVES_MAX = 5

    /** A new id for one utterance. */
    fun newId(): String = UUID.randomUUID().toString()

    /**
     * The readings a speech service returned, best first, as one request. Blank readings and repeats are dropped;
     * long ones are cut to what the shop PC accepts. Null when nothing usable was heard.
     */
    fun heard(lang: VoiceLang, readings: List<String>, id: String = newId()): Heard? {
        val clean = readings.map { it.trim().replace(Regex("\\s+"), " ").take(TEXT_MAX).trim() }
            .filter { it.isNotEmpty() }.distinct()
        val text = clean.firstOrNull() ?: return null
        return Heard(id, text, lang, clean.drop(1).take(ALTERNATIVES_MAX))
    }
}

/** Why the speech service could not hear, in terms the person can act on. */
enum class DictationError(val message: String) {
    NO_SPEECH("Nothing was heard. Hold the button and speak."),
    NO_ENGINE("This phone has no speech service. Install or enable Google's speech recognition."),
    NO_PERMISSION("Allow the microphone to speak to the shop PC."),
    NETWORK("The speech service needs the internet for this language. Download its offline pack, or try again."),
    LANGUAGE("This phone's speech service does not have that language yet. Add it in the phone's speech settings."),
    BUSY("The microphone is busy. Try again in a moment."),
    OTHER("The phone could not hear that. Try again.");

    companion object {
        fun of(code: Int): DictationError = when (code) {
            SpeechRecognizer.ERROR_NETWORK_TIMEOUT, SpeechRecognizer.ERROR_NETWORK,
            SpeechRecognizer.ERROR_SERVER, SpeechRecognizer.ERROR_SERVER_DISCONNECTED -> NETWORK
            SpeechRecognizer.ERROR_SPEECH_TIMEOUT, SpeechRecognizer.ERROR_NO_MATCH -> NO_SPEECH
            SpeechRecognizer.ERROR_RECOGNIZER_BUSY, SpeechRecognizer.ERROR_TOO_MANY_REQUESTS -> BUSY
            SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> NO_PERMISSION
            SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED, SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE -> LANGUAGE
            else -> OTHER
        }
    }
}

/** The words the voice screen uses, kept apart from the screen so they can be tested. */
object VoiceText {
    const val SENT = "Sent to the shop PC. Check it on its screen."
    const val PRIVACY = "Your words are turned into text by this phone's speech service, which may use the internet unless an offline pack for the language is installed. Only the text goes to the shop PC; no recording is kept."

    fun hint(mode: StationMode, online: Boolean): String = when {
        !online -> "The shop PC can't be reached."
        mode == StationMode.COUNTER -> "The shop PC is at the counter. What you say appears there to confirm."
        else -> "The shop PC is not at the counter. What you say waits there for two minutes."
    }

    fun heard(h: Heard): String = "Heard \u201c${h.text}\u201d"
}
