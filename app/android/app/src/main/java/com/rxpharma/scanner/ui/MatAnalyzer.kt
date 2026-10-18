package com.rxpharma.scanner.ui

import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import com.rxpharma.scanner.mat.DetectedMarker
import com.rxpharma.scanner.mat.FrameRotation
import com.rxpharma.scanner.mat.LumaFrame
import com.rxpharma.scanner.mat.MarkerDetector

/**
 * Looks for the mat's markers in the preview about five times a second. Reports the markers turned
 * upright (as the person sees the preview) with the size of that upright frame.
 */
class MatAnalyzer(private val onMarkers: (markers: List<DetectedMarker>, width: Int, height: Int) -> Unit) : ImageAnalysis.Analyzer {
    private val detector = MarkerDetector()
    private var last = 0L

    override fun analyze(image: ImageProxy) {
        try {
            val now = System.currentTimeMillis()
            if (now - last < MIN_INTERVAL_MS) return
            last = now
            val plane = image.planes[0]
            val w = image.width
            val h = image.height
            val buffer = plane.buffer
            val rowStride = plane.rowStride
            val data = ByteArray(w * h)
            for (y in 0 until h) {
                buffer.position(y * rowStride)
                buffer.get(data, y * w, w)
            }
            val markers = detector.detect(LumaFrame(w, h, data))
            val rotation = image.imageInfo.rotationDegrees
            val (uw, uh) = FrameRotation.size(w, h, rotation)
            onMarkers(FrameRotation.markers(markers, w, h, rotation), uw, uh)
        } catch (e: Throwable) {
            // a bad frame is skipped; the next one is tried
        } finally {
            image.close()
        }
    }

    private companion object {
        const val MIN_INTERVAL_MS = 200L
    }
}
