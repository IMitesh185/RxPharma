package com.rxpharma.scanner.device

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import com.rxpharma.scanner.shop.DictationError
import com.rxpharma.scanner.shop.VoiceLang

/** What the speech service reports while the person speaks. Called on the main thread. */
interface DictationListener {
    fun onListening()
    fun onPartial(text: String)
    /** The service's readings of what was said, best first. */
    fun onReadings(readings: List<String>)
    fun onFailed(error: DictationError)
}

/**
 * Turns speech into text with the phone's own speech service, asking for the shop's languages. It prefers a language
 * pack on the phone (works without the internet) and takes the service's several readings of one utterance, so
 * the shop PC can pick the one that matches its stock.
 *
 * Use from the main thread only (the Android speech API requires it).
 */
class Dictation(private val context: Context, private val listener: DictationListener) {
    private var recognizer: SpeechRecognizer? = null

    fun available(): Boolean = SpeechRecognizer.isRecognitionAvailable(context)

    fun start(lang: VoiceLang) {
        if (!available()) return listener.onFailed(DictationError.NO_ENGINE)
        cancel()
        val engine = SpeechRecognizer.createSpeechRecognizer(context)
        engine.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(params: Bundle?) = listener.onListening()
            override fun onPartialResults(partialResults: Bundle?) {
                partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.let(listener::onPartial)
            }

            override fun onResults(results: Bundle?) {
                val readings = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty()
                if (readings.isEmpty()) listener.onFailed(DictationError.NO_SPEECH) else listener.onReadings(readings)
            }

            override fun onError(error: Int) = listener.onFailed(DictationError.of(error))
            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(rmsdB: Float) {}
            override fun onBufferReceived(buffer: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onEvent(eventType: Int, params: Bundle?) {}
        })
        recognizer = engine
        engine.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang.tag)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, lang.tag)
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, MAX_READINGS)
            putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, context.packageName)
        })
    }

    /** The button was let go: finish what was heard. */
    fun stop() {
        recognizer?.stopListening()
    }

    /** Abandon whatever is in progress and free the microphone. */
    fun cancel() {
        recognizer?.run { cancel(); destroy() }
        recognizer = null
    }

    companion object {
        const val MAX_READINGS = 5
    }
}
