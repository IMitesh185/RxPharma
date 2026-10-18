package com.rxpharma.scanner.capture

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CaptureRequest
import android.hardware.camera2.CaptureResult
import android.hardware.camera2.TotalCaptureResult
import android.os.Build
import androidx.camera.camera2.interop.Camera2CameraControl
import androidx.camera.camera2.interop.CaptureRequestOptions
import androidx.camera.core.Camera
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.SurfaceOrientedMeteringPointFactory
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.core.content.ContextCompat
import com.google.common.util.concurrent.ListenableFuture
import com.rxpharma.ocr.ShotScore
import kotlinx.coroutines.delay
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlin.math.max

/** One still of a burst: the JPEG as the camera made it, how to turn it upright, and its scores. */
class Shot(val jpeg: ByteArray, val rotation: Int, val width: Int, val height: Int, val score: ShotScore) {
    /** The photo, upright. Full size: use once, for the best shot. */
    fun bitmap(): Bitmap {
        val raw = BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size) ?: error("The photo could not be decoded.")
        return if (rotation == 0) raw else Bitmap.createBitmap(raw, 0, 0, raw.width, raw.height, Matrix().apply { postRotate(rotation.toFloat()) }, true)
    }
}

/** The pick of a burst, with what [CaptureMeta] needs to say how it was taken. */
class BurstResult(
    val best: Shot,
    val index: Int,
    val count: Int,
    val allGlared: Boolean,
    val plan: CapturePlan,
    val torch: TorchPolicy,
    val profile: CapabilityProfile,
    val exposureTimeNs: Long,
    val iso: Int,
) {
    /** The capture details to send with this photo. */
    fun meta(
        config: CaptureConfig, appVersion: String, stripsPerPhoto: Int, slot: Int = 0, attempt: Int = 1, reader: String = "phone",
    ) = CaptureMeta(
        deviceModel = Build.MODEL ?: "", androidApi = Build.VERSION.SDK_INT, appVersion = appVersion, profile = profile.id,
        strategy = plan.strategy, torch = torch, exposureTimeNs = exposureTimeNs, iso = iso, exposureCompensation = plan.aeCompEv,
        aeLocked = plan.aeLock || plan.strategy == Strategy.A, afMode = plan.afMode, width = best.width, height = best.height,
        stripsPerPhoto = stripsPerPhoto, slot = slot, attempt = attempt, lighting = config.lighting,
        sharpness = best.score.sharpness, glare = best.score.glare, burst = count, burstPick = index + 1, reader = reader,
        trial = config.trial,
    )
}

/**
 * The back camera while a scanner screen is up: it holds the bound camera and still capture, remembers
 * what the preview's auto exposure settled on, and takes a [burst] with the locks the phone's
 * [CapabilityProfile] allows. Everything here runs on the main thread's coroutines; the stills are
 * delivered on a worker.
 */
class CaptureRig(private val context: Context) {
    @Volatile var camera: Camera? = null
        private set
    @Volatile var capture: ImageCapture? = null
        private set
    @Volatile var profile: CapabilityProfile? = null
        private set
    @Volatile private var lastPreview: Observed? = null
    @Volatile private var lastStill: Observed? = null
    private val worker: ExecutorService = Executors.newSingleThreadExecutor()

    val ready: Boolean get() = camera != null && capture != null

    /** Hooked to the preview's session so every result (preview and still) is seen. */
    val sessionCallback = object : CameraCaptureSession.CaptureCallback() {
        override fun onCaptureCompleted(session: CameraCaptureSession, request: CaptureRequest, result: TotalCaptureResult) {
            val time = result.get(CaptureResult.SENSOR_EXPOSURE_TIME) ?: return
            val iso = result.get(CaptureResult.SENSOR_SENSITIVITY) ?: return
            val seen = Observed(time, iso, result.get(CaptureResult.LENS_FOCUS_DISTANCE) ?: 0f)
            if (request.get(CaptureRequest.CONTROL_CAPTURE_INTENT) == CaptureRequest.CONTROL_CAPTURE_INTENT_STILL_CAPTURE) lastStill = seen
            else lastPreview = seen
        }
    }

    /** A still capture tuned for a quick burst; [highRes] asks for the biggest picture the camera makes. */
    fun newCapture(highRes: Boolean): ImageCapture {
        val builder = ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY)
        if (highRes) {
            builder.setResolutionSelector(
                ResolutionSelector.Builder()
                    .setResolutionStrategy(ResolutionStrategy.HIGHEST_AVAILABLE_STRATEGY)
                    .setAllowedResolutionMode(ResolutionSelector.PREFER_HIGHER_RESOLUTION_OVER_CAPTURE_RATE)
                    .build(),
            )
        }
        return builder.build()
    }

    fun onBound(camera: Camera, capture: ImageCapture) {
        this.camera = camera
        this.capture = capture
        profile = runCatching { Camera2Capabilities.read(camera.cameraInfo) }.getOrNull()
    }

    fun onUnbound() {
        camera = null
        capture = null
        lastPreview = null
        lastStill = null
    }

    fun torch(on: Boolean) {
        camera?.cameraControl?.enableTorch(on)
    }

    /** The long side of the stills the camera will deliver (what CameraX chose), else the best the phone makes. */
    fun stillLongSide(): Int {
        capture?.resolutionInfo?.resolution?.let { return max(it.width, it.height) }
        return profile?.let { max(max(it.maxStillWidth, it.maxStillHeight), max(it.maxResWidth, it.maxResHeight)) } ?: 0
    }

    /**
     * Take [count] stills in a row with exposure and focus fixed as the phone allows, score each for
     * sharpness and glare, and return the best. Torch per [torch]; everything is put back afterwards.
     */
    suspend fun burst(count: Int, torch: TorchPolicy, highRes: Boolean = false): BurstResult {
        val cam = camera ?: error("The camera is not ready yet.")
        val cap = capture ?: error("The camera is not ready yet.")
        val prof = profile ?: CapabilityProfile(id = "unknown")
        val control = cam.cameraControl
        val c2 = Camera2CameraControl.from(control)
        try {
            if (torch.torchOn) {
                runCatching { control.enableTorch(true).await() }
                delay(TORCH_SETTLE_MS)
            }
            val centre = SurfaceOrientedMeteringPointFactory(1f, 1f).createPoint(0.5f, 0.5f)
            val action = FocusMeteringAction.Builder(centre, FocusMeteringAction.FLAG_AF or FocusMeteringAction.FLAG_AE)
                .disableAutoCancel().build()
            withTimeoutOrNull(FOCUS_TIMEOUT_MS) { runCatching { control.startFocusAndMetering(action).await() } }
            delay(AE_SETTLE_MS)

            val plan = planCapture(prof, chooseStrategy(prof), torch, lastPreview)
            applyPlan(plan, c2, control)
            delay(AE_SETTLE_MS)

            val shots = ArrayList<Shot>()
            repeat(count.coerceIn(1, CaptureConfig.MAX_BURST)) { shots += takeShot(cap) }
            val pick = ShotScore.pick(shots.map { it.score })!!
            val seen = lastStill ?: lastPreview
            return BurstResult(
                best = shots[pick.index], index = pick.index, count = shots.size, allGlared = pick.allGlared, plan = plan,
                torch = torch, profile = prof,
                exposureTimeNs = plan.exposureTimeNs ?: seen?.exposureTimeNs ?: 0L, iso = plan.iso ?: seen?.iso ?: 0,
            )
        } finally {
            runCatching { c2.clearCaptureRequestOptions() }
            runCatching { control.setExposureCompensationIndex(0) }
            runCatching { control.cancelFocusAndMetering() }
            if (torch.torchOn) runCatching { control.enableTorch(false) }
        }
    }

    private suspend fun applyPlan(plan: CapturePlan, c2: Camera2CameraControl, control: androidx.camera.core.CameraControl) {
        val options = CaptureRequestOptions.Builder()
        when (plan.strategy) {
            Strategy.A -> {
                options.setCaptureRequestOption(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_OFF)
                    .setCaptureRequestOption(CaptureRequest.SENSOR_EXPOSURE_TIME, plan.exposureTimeNs!!)
                    .setCaptureRequestOption(CaptureRequest.SENSOR_SENSITIVITY, plan.iso!!)
                    .setCaptureRequestOption(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_OFF)
                    .setCaptureRequestOption(CaptureRequest.LENS_FOCUS_DISTANCE, plan.focusDiopters!!)
            }
            Strategy.B -> {
                if (plan.aeCompIndex != 0) runCatching { control.setExposureCompensationIndex(plan.aeCompIndex).await() }
                options.setCaptureRequestOption(CaptureRequest.CONTROL_AE_LOCK, true)
            }
            Strategy.C -> Unit
        }
        runCatching { c2.setCaptureRequestOptions(options.build()).await() }
    }

    private suspend fun takeShot(cap: ImageCapture): Shot = suspendCancellableCoroutine { cont ->
        cap.takePicture(worker, object : ImageCapture.OnImageCapturedCallback() {
            override fun onCaptureSuccess(image: ImageProxy) {
                try {
                    val buffer = image.planes[0].buffer
                    val bytes = ByteArray(buffer.remaining()).also { buffer.get(it) }
                    val rotation = image.imageInfo.rotationDegrees
                    val sideways = rotation == 90 || rotation == 270
                    val w = if (sideways) image.height else image.width
                    val h = if (sideways) image.width else image.height
                    cont.resume(Shot(bytes, rotation, w, h, score(bytes)))
                } catch (e: Throwable) {
                    cont.resumeWithException(e)
                } finally {
                    image.close()
                }
            }

            override fun onError(exception: ImageCaptureException) {
                cont.resumeWithException(IllegalStateException(exception.message ?: "The camera could not take the photo.", exception))
            }
        })
    }

    /** Sharpness and glare on a copy decoded at about 1000 px, so a 50 MP still scores in milliseconds. */
    private fun score(jpeg: ByteArray): ShotScore {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size, bounds)
        var sample = 1
        while (max(bounds.outWidth, bounds.outHeight) / (sample * 2) >= SCORE_SIDE) sample *= 2
        val bmp = BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size, BitmapFactory.Options().apply { inSampleSize = sample })
            ?: return ShotScore(0.0, 1.0)
        val pixels = IntArray(bmp.width * bmp.height)
        bmp.getPixels(pixels, 0, bmp.width, 0, 0, bmp.width, bmp.height)
        val result = ShotScore.assess(ShotScore.luminance(pixels), bmp.width, bmp.height)
        bmp.recycle()
        return result
    }

    private suspend fun <T> ListenableFuture<T>.await(): T = suspendCancellableCoroutine { cont ->
        addListener({
            try {
                cont.resume(get())
            } catch (e: Exception) {
                cont.resumeWithException(e)
            }
        }, ContextCompat.getMainExecutor(context))
    }

    companion object {
        private const val TORCH_SETTLE_MS = 300L
        private const val AE_SETTLE_MS = 200L
        private const val FOCUS_TIMEOUT_MS = 3_000L
        private const val SCORE_SIDE = 1000
    }
}
