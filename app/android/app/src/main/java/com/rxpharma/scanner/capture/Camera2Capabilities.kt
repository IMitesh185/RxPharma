package com.rxpharma.scanner.capture

import android.graphics.ImageFormat
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraMetadata
import android.hardware.camera2.params.StreamConfigurationMap
import android.os.Build
import android.util.Range
import android.util.Rational
import androidx.camera.camera2.interop.Camera2CameraInfo
import androidx.camera.core.CameraInfo

/** Reads the back camera's [CapabilityProfile] from its Camera2 characteristics. */
object Camera2Capabilities {

    fun read(info: CameraInfo, model: String = Build.MODEL ?: ""): CapabilityProfile {
        val c2 = Camera2CameraInfo.from(info)
        fun <T> get(key: CameraCharacteristics.Key<T>): T? = runCatching { c2.getCameraCharacteristic(key) }.getOrNull()

        val ae: Range<Int>? = get(CameraCharacteristics.CONTROL_AE_COMPENSATION_RANGE)
        val step: Rational? = get(CameraCharacteristics.CONTROL_AE_COMPENSATION_STEP)
        val caps = get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES) ?: IntArray(0)
        val time: Range<Long>? = get(CameraCharacteristics.SENSOR_INFO_EXPOSURE_TIME_RANGE)
        val iso: Range<Int>? = get(CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE)
        val still = largest(get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP))
        val maxRes = if (Build.VERSION.SDK_INT >= 31) {
            largest(get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP_MAXIMUM_RESOLUTION))
        } else {
            null
        }
        val cameraId = c2.cameraId
        val draft = CapabilityProfile(
            id = "",
            cameraId = cameraId,
            hasFlash = get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true,
            aeLockAvailable = get(CameraCharacteristics.CONTROL_AE_LOCK_AVAILABLE) == true,
            aeCompMinIndex = ae?.lower ?: 0,
            aeCompMaxIndex = ae?.upper ?: 0,
            aeCompStep = step?.toDouble() ?: 0.0,
            manualSensor = CameraMetadata.REQUEST_AVAILABLE_CAPABILITIES_MANUAL_SENSOR in caps,
            exposureTimeMinNs = time?.lower ?: 0,
            exposureTimeMaxNs = time?.upper ?: 0,
            isoMin = iso?.lower ?: 0,
            isoMax = iso?.upper ?: 0,
            afModes = (get(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES) ?: IntArray(0)).toSet(),
            minFocusDistance = get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE) ?: 0f,
            maxStillWidth = still?.first ?: 0,
            maxStillHeight = still?.second ?: 0,
            maxResWidth = maxRes?.first ?: 0,
            maxResHeight = maxRes?.second ?: 0,
        )
        return draft.copy(id = CapabilityProfile.makeId(model, cameraId, draft.fingerprint()))
    }

    private fun largest(map: StreamConfigurationMap?): Pair<Int, Int>? =
        map?.getOutputSizes(ImageFormat.JPEG)?.maxByOrNull { it.width.toLong() * it.height }?.let { it.width to it.height }
}
