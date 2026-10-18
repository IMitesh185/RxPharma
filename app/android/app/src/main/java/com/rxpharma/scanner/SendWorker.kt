package com.rxpharma.scanner

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.rxpharma.scanner.shop.OutboxSender
import com.rxpharma.scanner.shop.ShopError
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.util.concurrent.TimeUnit

/**
 * Sends waiting prescription photos when the app is not on screen, or when Android has stopped
 * the app and the person comes back in range. While the app is open its own sender does the
 * same job; both take the outbox's lock, and the server ignores a photo it already has.
 *
 * There is deliberately no network constraint: a shop's Wi-Fi often has no internet, and
 * Android would then never call this a "connected" network.
 */
class SendWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val app = applicationContext as ScannerApp
        if (app.server.value == null || app.outbox.count() == 0) return Result.success()
        val error = withContext(Dispatchers.IO) { OutboxSender(app.outbox, app.api).sendAll { app.sender.results.tryEmit(it) } }
        app.sender.refresh()
        return when {
            error == null -> Result.success()
            error.kind == ShopError.Kind.UNPAIRED -> Result.success()     // nothing more this phone can do
            else -> Result.retry()
        }
    }

    companion object {
        private const val NAME = "send-prescriptions"

        fun schedule(context: Context) {
            val request = OneTimeWorkRequestBuilder<SendWorker>()
                .setBackoffCriteria(BackoffPolicy.LINEAR, 30, TimeUnit.SECONDS)
                .build()
            WorkManager.getInstance(context).enqueueUniqueWork(NAME, ExistingWorkPolicy.KEEP, request)
        }
    }
}
