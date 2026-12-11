package uz.hamroh.app

import android.annotation.SuppressLint
import android.content.Context
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureRequest
import android.media.MediaRecorder
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Ekransiz video (Camera2 + MediaRecorder): oldi yoki orqa kamera, 60 soniyagacha, galereyaga (Movies/HAMROH). */
object VideoRec {
    @Volatile var busy = false

    @SuppressLint("MissingPermission")
    fun record(ctx: Context, facing: Int, seconds: Int, audio: Boolean): Pair<String, Int> {
        if (busy) throw IllegalStateException("Video allaqachon yozilmoqda")
        busy = true
        try { return run(ctx, facing, seconds.coerceIn(3, 60), audio) } finally { busy = false }
    }

    @SuppressLint("MissingPermission")
    private fun run(ctx: Context, facing: Int, seconds: Int, audio: Boolean): Pair<String, Int> {
        val cm = ctx.getSystemService(CameraManager::class.java)
        val want = if (facing == 1) CameraCharacteristics.LENS_FACING_FRONT else CameraCharacteristics.LENS_FACING_BACK
        val id = cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it).get(CameraCharacteristics.LENS_FACING) == want }
            ?: cm.cameraIdList.firstOrNull() ?: throw IllegalStateException("Kamera topilmadi")
        val ch = cm.getCameraCharacteristics(id)
        val map = ch.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP) ?: throw IllegalStateException("Kamera sozlamasi yo'q")
        val sizes = map.getOutputSizes(MediaRecorder::class.java)
        val size = sizes.filter { it.width <= 1920 && it.height <= 1080 }.maxByOrNull { it.width * it.height }
            ?: sizes.minByOrNull { it.width * it.height } ?: throw IllegalStateException("Video o'lchami yo'q")
        val orient = ch.get(CameraCharacteristics.SENSOR_ORIENTATION) ?: 90

        val target = Gallery.open(ctx, true, Gallery.name(if (facing == 1) "oldi" else "orqa", "mp4"))
        @Suppress("DEPRECATION")
        val rec = if (Build.VERSION.SDK_INT >= 31) MediaRecorder(ctx) else MediaRecorder()
        val thread = HandlerThread("hamroh-video").apply { start() }
        val h = Handler(thread.looper)
        var device: CameraDevice? = null
        var session: CameraCaptureSession? = null
        var started = false
        var error = ""
        val ready = CountDownLatch(1)
        try {
            if (audio) rec.setAudioSource(MediaRecorder.AudioSource.CAMCORDER)
            rec.setVideoSource(MediaRecorder.VideoSource.SURFACE)
            rec.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            rec.setOutputFile(target.pfd.fileDescriptor)
            rec.setVideoEncoder(MediaRecorder.VideoEncoder.H264)
            rec.setVideoSize(size.width, size.height)
            rec.setVideoFrameRate(30)
            rec.setVideoEncodingBitRate(if (size.width >= 1920) 8_000_000 else 5_000_000)
            if (audio) {
                rec.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
                rec.setAudioEncodingBitRate(128_000)
                rec.setAudioSamplingRate(44_100)
            }
            rec.setOrientationHint(orient)
            rec.setMaxDuration(seconds * 1000 + 2000)
            rec.prepare()

            cm.openCamera(id, object : CameraDevice.StateCallback() {
                override fun onOpened(cam: CameraDevice) {
                    device = cam
                    @Suppress("DEPRECATION")
                    cam.createCaptureSession(listOf(rec.surface), object : CameraCaptureSession.StateCallback() {
                        override fun onConfigured(s: CameraCaptureSession) {
                            session = s
                            try {
                                val req = cam.createCaptureRequest(CameraDevice.TEMPLATE_RECORD).apply {
                                    addTarget(rec.surface)
                                    set(CaptureRequest.CONTROL_MODE, CaptureRequest.CONTROL_MODE_AUTO)
                                    set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO)
                                }
                                s.setRepeatingRequest(req.build(), null, h)
                                rec.start()
                                started = true
                            } catch (e: Exception) { error = e.toString() }
                            ready.countDown()
                        }

                        override fun onConfigureFailed(s: CameraCaptureSession) { error = "sessiya sozlanmadi"; ready.countDown() }
                    }, h)
                }

                override fun onDisconnected(cam: CameraDevice) { error = "kamera uzildi"; ready.countDown() }
                override fun onError(cam: CameraDevice, e: Int) {
                    error = if (e == ERROR_CAMERA_IN_USE || e == ERROR_MAX_CAMERAS_IN_USE) "kamera band" else "kamera xatosi $e"
                    ready.countDown()
                }
            }, h)
            ready.await(12, TimeUnit.SECONDS)
            if (!started) throw IllegalStateException("Video boshlanmadi ($error). Telefon qulflangan yoki kamera band bo'lishi mumkin.")
            Thread.sleep(seconds * 1000L)
            try { session?.stopRepeating() } catch (_: Exception) {}
            rec.stop()
            return target.done() to seconds
        } catch (e: Exception) {
            target.fail()
            throw e
        } finally {
            try { rec.reset(); rec.release() } catch (_: Exception) {}
            try { session?.close() } catch (_: Exception) {}
            try { device?.close() } catch (_: Exception) {}
            thread.quitSafely()
        }
    }
}
