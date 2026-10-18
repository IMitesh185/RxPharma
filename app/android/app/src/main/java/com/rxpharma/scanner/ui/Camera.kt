package com.rxpharma.scanner.ui

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.view.MotionEvent
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.UseCase
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import com.rxpharma.scanner.shop.PrescriptionPhoto
import com.rxpharma.scanner.shop.PrescriptionRules
import java.io.ByteArrayOutputStream
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/** Takes the one still photo of a prescription (rear camera). */
class PhotoTaker {
    @Volatile var capture: ImageCapture? = null
    private val worker: ExecutorService = Executors.newSingleThreadExecutor()

    /** [onPhoto] gets a JPEG already turned upright and made small enough to send. Called off the main thread. */
    fun take(onPhoto: (ByteArray) -> Unit, onError: (String) -> Unit) {
        val cap = capture ?: return onError("The camera is not ready yet.")
        cap.takePicture(worker, object : ImageCapture.OnImageCapturedCallback() {
            override fun onCaptureSuccess(image: ImageProxy) {
                val result = try {
                    val buffer = image.planes[0].buffer
                    val bytes = ByteArray(buffer.remaining()).also { buffer.get(it) }
                    runCatching { preparePhoto(bytes, image.imageInfo.rotationDegrees) }
                } finally {
                    image.close()
                }
                result.onSuccess(onPhoto).onFailure { onError("The photo could not be made ready. Try again.") }
            }

            override fun onError(exception: ImageCaptureException) = onError("The camera could not take the photo. Try again.")
        })
    }
}

/**
 * Turns the camera's JPEG upright, scales it so the long side is about 2400 px and saves it as a JPEG well under
 * the server's 4 MB limit, keeping it legible.
 */
fun preparePhoto(jpeg: ByteArray, rotationDegrees: Int): ByteArray {
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size, bounds)
    val options = BitmapFactory.Options().apply { inSampleSize = PrescriptionPhoto.sampleSize(bounds.outWidth, bounds.outHeight) }
    val decoded = BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size, options) ?: error("not a picture")
    val turned = rotationDegrees % 180 != 0
    val width = if (turned) decoded.height else decoded.width
    val height = if (turned) decoded.width else decoded.height
    val (targetWidth, _) = PrescriptionPhoto.scaledSize(width, height)
    val scale = targetWidth.toFloat() / width
    val matrix = Matrix().apply {
        postRotate(rotationDegrees.toFloat())
        postScale(scale, scale)
    }
    val upright = Bitmap.createBitmap(decoded, 0, 0, decoded.width, decoded.height, matrix, true)
    try {
        var smallest = ByteArray(0)
        for (quality in PrescriptionPhoto.QUALITIES) {
            val out = ByteArrayOutputStream()
            upright.compress(Bitmap.CompressFormat.JPEG, quality, out)
            smallest = out.toByteArray()
            if (smallest.size <= PrescriptionPhoto.TARGET_BYTES) break
        }
        check(smallest.size <= PrescriptionRules.PHOTO_MAX_BYTES) { "photo too big" }
        return smallest
    } finally {
        if (upright !== decoded) decoded.recycle()
        upright.recycle()
    }
}

/** A small preview of a prepared JPEG for the check screen. */
fun decodePreview(jpeg: ByteArray, side: Int = 1200): Bitmap? {
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size, bounds)
    var sample = 1
    while (maxOf(bounds.outWidth, bounds.outHeight) / (sample * 2) >= side) sample *= 2
    return BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size, BitmapFactory.Options().apply { inSampleSize = sample })
}

/** Asks for the camera once; shows why it is needed if refused. */
@Composable
fun CameraPermission(content: @Composable () -> Unit) {
    val context = LocalContext.current
    var granted by remember {
        mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED)
    }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    LaunchedEffect(Unit) { if (!granted) launcher.launch(Manifest.permission.CAMERA) }
    if (granted) content() else Column(Modifier.padding(16.dp)) {
        Text("The camera is needed to read the pairing code and to photograph a prescription.")
        Button(onClick = { launcher.launch(Manifest.permission.CAMERA) }) { Text("Allow the camera") }
    }
}

/**
 * The back camera: live preview, plus a QR reader ([analyzer]) or a still photo taker ([taker]). Tap to focus.
 */
@Composable
fun CameraBox(modifier: Modifier, analyzer: ImageAnalysis.Analyzer? = null, taker: PhotoTaker? = null) {
    val context = LocalContext.current
    val owner = context as ComponentActivity
    val view = remember { PreviewView(context).apply { scaleType = PreviewView.ScaleType.FILL_CENTER } }
    DisposableEffect(analyzer, taker) {
        val future = ProcessCameraProvider.getInstance(context)
        val analysis = Executors.newSingleThreadExecutor()
        future.addListener({
            val provider = future.get()
            val cases = mutableListOf<UseCase>(Preview.Builder().build().also { it.setSurfaceProvider(view.surfaceProvider) })
            analyzer?.let { a ->
                cases += ImageAnalysis.Builder().setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
                    .also { it.setAnalyzer(analysis, a) }
            }
            taker?.let { t ->
                cases += ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY).build()
                    .also { t.capture = it }
            }
            runCatching {
                provider.unbindAll()
                val camera = provider.bindToLifecycle(owner, CameraSelector.DEFAULT_BACK_CAMERA, *cases.toTypedArray())
                view.setOnTouchListener { v, event ->
                    if (event.action == MotionEvent.ACTION_UP) {
                        val point = view.meteringPointFactory.createPoint(event.x, event.y)
                        camera.cameraControl.startFocusAndMetering(FocusMeteringAction.Builder(point).build())
                        v.performClick()
                    }
                    true
                }
            }
        }, ContextCompat.getMainExecutor(context))
        onDispose {
            runCatching { future.get().unbindAll() }
            taker?.capture = null
            analysis.shutdown()
        }
    }
    AndroidView(factory = { view }, modifier = modifier)
}
