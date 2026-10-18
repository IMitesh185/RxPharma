package com.rxpharma.scanner.ui

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Matrix
import android.view.MotionEvent
import android.util.Size
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.camera2.interop.Camera2Interop
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.FocusMeteringAction
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.UseCase
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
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
import com.rxpharma.scanner.capture.CaptureRig
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/** Takes full-resolution photos for reading; the preview is only for aiming. */
class PhotoTaker {
    @Volatile var capture: ImageCapture? = null
    @Volatile var camera: Camera? = null
    private val worker: ExecutorService = Executors.newSingleThreadExecutor()

    fun take(onPhoto: (Bitmap) -> Unit, onError: (String) -> Unit) {
        val cap = capture ?: return onError("The camera is not ready yet.")
        cap.takePicture(worker, object : ImageCapture.OnImageCapturedCallback() {
            override fun onCaptureSuccess(image: ImageProxy) {
                val rotation = image.imageInfo.rotationDegrees
                val photo = try { image.toBitmap() } finally { image.close() }
                onPhoto(if (rotation == 0) photo else Bitmap.createBitmap(photo, 0, 0, photo.width, photo.height,
                    Matrix().apply { postRotate(rotation.toFloat()) }, true))
            }

            override fun onError(exception: ImageCaptureException) = onError(exception.message ?: "The camera could not take the photo.")
        })
    }

    fun torch(on: Boolean) {
        camera?.cameraControl?.enableTorch(on)
    }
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
        Text("The camera is needed to scan strips and the pairing code.")
        Button(onClick = { launcher.launch(Manifest.permission.CAMERA) }) { Text("Allow the camera") }
    }
}

/**
 * The back camera: live preview, plus a QR reader and/or a photo taker. Tap to focus. With a [rig] the preview
 * also feeds it the camera's own exposure readings and a burst-ready still capture is bound ([highRes]: the
 * biggest picture the camera makes). [analysisSize] asks for a larger analysis frame than the 640x480 default.
 */
@Composable
fun CameraBox(
    modifier: Modifier, analyzer: ImageAnalysis.Analyzer? = null, taker: PhotoTaker? = null,
    rig: CaptureRig? = null, highRes: Boolean = false, analysisSize: Size? = null,
) {
    val context = LocalContext.current
    val owner = context as ComponentActivity
    val view = remember { PreviewView(context).apply { scaleType = PreviewView.ScaleType.FILL_CENTER } }
    DisposableEffect(analyzer, taker, rig, highRes) {
        val future = ProcessCameraProvider.getInstance(context)
        val analysis = Executors.newSingleThreadExecutor()
        future.addListener({
            val provider = future.get()
            val previewBuilder = Preview.Builder()
            rig?.let { Camera2Interop.Extender(previewBuilder).setSessionCaptureCallback(it.sessionCallback) }
            val cases = mutableListOf<UseCase>(previewBuilder.build().also { it.setSurfaceProvider(view.surfaceProvider) })
            analyzer?.let { a ->
                val builder = ImageAnalysis.Builder().setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                analysisSize?.let {
                    builder.setResolutionSelector(
                        ResolutionSelector.Builder()
                            .setResolutionStrategy(ResolutionStrategy(it, ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER)).build(),
                    )
                }
                cases += builder.build().also { it.setAnalyzer(analysis, a) }
            }
            taker?.let { t ->
                cases += ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY).build()
                    .also { t.capture = it }
            }
            val rigCapture = rig?.newCapture(highRes)?.also { cases += it }
            runCatching {
                provider.unbindAll()
                val camera = provider.bindToLifecycle(owner, CameraSelector.DEFAULT_BACK_CAMERA, *cases.toTypedArray())
                taker?.camera = camera
                if (rig != null && rigCapture != null) rig.onBound(camera, rigCapture)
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
            taker?.camera = null
            rig?.onUnbound()
            analysis.shutdown()
        }
    }
    AndroidView(factory = { view }, modifier = modifier)
}
