package uz.hamroh.app

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.ImageFormat
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureRequest
import android.media.ImageReader
import android.os.Handler
import android.os.HandlerThread
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Ekransiz kamera rasmi (Camera2): 1 soniya yorug'likka moslashadi, keyin bitta JPEG oladi. */
object CameraShot {
    @SuppressLint("MissingPermission")
    fun take(ctx: Context, facing: Int): ByteArray {
        val cm = ctx.getSystemService(CameraManager::class.java)
        val want = if (facing == 1) CameraCharacteristics.LENS_FACING_FRONT else CameraCharacteristics.LENS_FACING_BACK
        val id = cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it).get(CameraCharacteristics.LENS_FACING) == want }
            ?: cm.cameraIdList.firstOrNull() ?: throw IllegalStateException("Kamera topilmadi")
        val ch = cm.getCameraCharacteristics(id)
        val map = ch.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP) ?: throw IllegalStateException("Kamera sozlamasi yo'q")
        val sizes = map.getOutputSizes(ImageFormat.JPEG)
        val size = sizes.filter { it.width <= 1920 }.maxByOrNull { it.width * it.height } ?: sizes.minByOrNull { it.width * it.height }!!
        val orient = ch.get(CameraCharacteristics.SENSOR_ORIENTATION) ?: 90

        val thread = HandlerThread("hamroh-kamera").apply { start() }
        val h = Handler(thread.looper)
        val reader = ImageReader.newInstance(size.width, size.height, ImageFormat.JPEG, 3)
        val done = CountDownLatch(1)
        var take = false
        var result: ByteArray? = null
        var error = ""
        var device: CameraDevice? = null
        var session: CameraCaptureSession? = null

        reader.setOnImageAvailableListener({ r ->
            val img = r.acquireLatestImage() ?: return@setOnImageAvailableListener
            try {
                if (take && result == null) {
                    val buf = img.planes[0].buffer
                    result = ByteArray(buf.remaining()).also { buf.get(it) }
                    done.countDown()
                }
            } finally { img.close() }
        }, h)

        try {
            cm.openCamera(id, object : CameraDevice.StateCallback() {
                override fun onOpened(cam: CameraDevice) {
                    device = cam
                    @Suppress("DEPRECATION")
                    cam.createCaptureSession(listOf(reader.surface), object : CameraCaptureSession.StateCallback() {
                        override fun onConfigured(s: CameraCaptureSession) {
                            session = s
                            try {
                                val preview = cam.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply {
                                    addTarget(reader.surface)
                                    set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_ON)
                                    set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE)
                                }
                                s.setRepeatingRequest(preview.build(), null, h)
                                h.postDelayed({
                                    try {
                                        s.stopRepeating()
                                        val still = cam.createCaptureRequest(CameraDevice.TEMPLATE_STILL_CAPTURE).apply {
                                            addTarget(reader.surface)
                                            set(CaptureRequest.JPEG_ORIENTATION, orient)
                                            set(CaptureRequest.JPEG_QUALITY, 80.toByte())
                                        }
                                        take = true
                                        s.capture(still.build(), null, h)
                                    } catch (e: Exception) { error = e.toString(); done.countDown() }
                                }, 1200)
                            } catch (e: Exception) { error = e.toString(); done.countDown() }
                        }

                        override fun onConfigureFailed(s: CameraCaptureSession) { error = "sessiya sozlanmadi"; done.countDown() }
                    }, h)
                }

                override fun onDisconnected(cam: CameraDevice) { error = "kamera uzildi"; done.countDown() }
                override fun onError(cam: CameraDevice, e: Int) {
                    error = if (e == ERROR_CAMERA_IN_USE || e == ERROR_MAX_CAMERAS_IN_USE) "kamera band" else "kamera xatosi $e"
                    done.countDown()
                }
            }, h)
            done.await(15, TimeUnit.SECONDS)
        } finally {
            try { session?.close() } catch (_: Exception) {}
            try { device?.close() } catch (_: Exception) {}
            try { reader.close() } catch (_: Exception) {}
            thread.quitSafely()
        }
        return result ?: throw IllegalStateException(
            "Kamera rasm olmadi ($error). Telefon qulflangan bo'lsa yoki boshqa ilova kamerani ishlatayotgan bo'lsa shunday bo'ladi.")
    }
}
