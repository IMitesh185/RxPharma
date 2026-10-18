package com.rxpharma.scanner.device

import android.content.Context
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager

/** Distinct sounds and buzzes, so a busy pharmacist hears the result without looking. */
class Feedback(context: Context) {
    private val tones = runCatching { ToneGenerator(AudioManager.STREAM_NOTIFICATION, 90) }.getOrNull()
    private val vibrator: Vibrator? =
        if (Build.VERSION.SDK_INT >= 31) context.getSystemService(VibratorManager::class.java)?.defaultVibrator
        else @Suppress("DEPRECATION") context.getSystemService(Vibrator::class.java)

    /** One short beep: matched the bill. */
    fun good() = play(ToneGenerator.TONE_PROP_ACK, longArrayOf(0, 40))

    /** Two beeps: read, but a person must look (differs from the bill, unsure, which line?). */
    fun check() = play(ToneGenerator.TONE_PROP_BEEP2, longArrayOf(0, 60, 80, 60))

    /** Long low tone and buzz: refused, not on this bill, or could not read. */
    fun bad() = play(ToneGenerator.TONE_SUP_ERROR, longArrayOf(0, 300))

    private fun play(tone: Int, pattern: LongArray) {
        runCatching { tones?.startTone(tone, 200) }
        runCatching { vibrator?.vibrate(VibrationEffect.createWaveform(pattern, -1)) }
    }
}
