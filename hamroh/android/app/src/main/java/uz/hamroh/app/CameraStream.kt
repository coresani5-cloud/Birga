package uz.hamroh.app

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageFormat
import android.graphics.Matrix
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureRequest
import android.media.ImageReader
import android.os.Handler
import android.os.HandlerThread
import android.util.Base64
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Jonli kamera oqimi: kamerani ochiq ushlab turadi, har «frame» so'rovida eng so'nggi kadrni darhol qaytaradi.
 *  5 soniya so'ralmasa — kamerani yopadi (batareya va kamerani bo'shatish uchun). */
object CameraStream {
    private var thread: HandlerThread? = null
    private var h: Handler? = null
    private var device: CameraDevice? = null
    private var session: CameraCaptureSession? = null
    private var reader: ImageReader? = null
    private var curFacing = -1
    private var orient = 90
    @Volatile private var latest: ByteArray? = null
    @Volatile private var lastAsk = 0L

    @Synchronized
    @SuppressLint("MissingPermission")
    fun frame(ctx: Context, facing: Int, maxW: Int): JSONObject {
        lastAsk = System.currentTimeMillis()
        if (device == null || curFacing != facing) { close(); start(ctx, facing) }
        // birinchi kadrni kutamiz
        var wait = 0
        while (latest == null && wait < 3000) { Thread.sleep(80); wait += 80 }
        val raw = latest ?: throw IllegalStateException("Kamera kadri yo'q. Telefon qulflangan yoki kamera band bo'lishi mumkin.")
        scheduleIdleClose()
        val scaled = scale(raw, maxW)
        return JSONObject().put("image_b64", Base64.encodeToString(scaled, Base64.NO_WRAP)).put("mime", "image/jpeg")
            .put("kamera", if (facing == 1) "oldi" else "orqa").put("jonli", true)
    }

    private fun scale(jpeg: ByteArray, maxW: Int): ByteArray {
        return try {
            val b = BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size) ?: return jpeg
            val needRotate = orient % 360 != 0
            val bmp = if (b.width > maxW || needRotate) {
                val m = Matrix()
                if (b.width > maxW) { val s = maxW.toFloat() / b.width; m.postScale(s, s) }
                if (needRotate) m.postRotate(orient.toFloat())
                Bitmap.createBitmap(b, 0, 0, b.width, b.height, m, true)
            } else b
            val out = ByteArrayOutputStream()
            bmp.compress(Bitmap.CompressFormat.JPEG, 60, out)
            out.toByteArray()
        } catch (_: Exception) { jpeg }
    }

    @SuppressLint("MissingPermission")
    private fun start(ctx: Context, facing: Int) {
        val cm = ctx.getSystemService(CameraManager::class.java)
        val want = if (facing == 1) CameraCharacteristics.LENS_FACING_FRONT else CameraCharacteristics.LENS_FACING_BACK
        val id = cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it).get(CameraCharacteristics.LENS_FACING) == want }
            ?: cm.cameraIdList.firstOrNull() ?: throw IllegalStateException("Kamera topilmadi")
        val ch = cm.getCameraCharacteristics(id)
        val map = ch.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP) ?: throw IllegalStateException("Kamera sozlamasi yo'q")
        val sizes = map.getOutputSizes(ImageFormat.JPEG)
        val size = sizes.filter { it.width <= 1280 }.maxByOrNull { it.width.toLong() * it.height }
            ?: sizes.minByOrNull { it.width.toLong() * it.height }!!
        orient = ch.get(CameraCharacteristics.SENSOR_ORIENTATION) ?: 90
        curFacing = facing
        latest = null

        val t = HandlerThread("hamroh-live").apply { start() }
        thread = t
        val hh = Handler(t.looper); h = hh
        val r = ImageReader.newInstance(size.width, size.height, ImageFormat.JPEG, 2)
        reader = r
        r.setOnImageAvailableListener({ ir ->
            val img = ir.acquireLatestImage() ?: return@setOnImageAvailableListener
            try {
                val buf = img.planes[0].buffer
                latest = ByteArray(buf.remaining()).also { buf.get(it) }
            } catch (_: Exception) {} finally { img.close() }
        }, hh)

        val opened = CountDownLatch(1)
        var err = ""
        cm.openCamera(id, object : CameraDevice.StateCallback() {
            override fun onOpened(cam: CameraDevice) {
                device = cam
                @Suppress("DEPRECATION")
                cam.createCaptureSession(listOf(r.surface), object : CameraCaptureSession.StateCallback() {
                    override fun onConfigured(s: CameraCaptureSession) {
                        session = s
                        try {
                            val req = cam.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply {
                                addTarget(r.surface)
                                set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_ON)
                                set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE)
                            }
                            s.setRepeatingRequest(req.build(), null, hh)
                        } catch (e: Exception) { err = e.toString() }
                        opened.countDown()
                    }
                    override fun onConfigureFailed(s: CameraCaptureSession) { err = "sessiya sozlanmadi"; opened.countDown() }
                }, hh)
            }
            override fun onDisconnected(cam: CameraDevice) { err = "kamera uzildi"; opened.countDown() }
            override fun onError(cam: CameraDevice, e: Int) { err = "kamera xatosi $e"; opened.countDown() }
        }, hh)
        if (!opened.await(6, TimeUnit.SECONDS) || device == null) { close(); throw IllegalStateException("Kamera ochilmadi ($err)") }
    }

    private fun scheduleIdleClose() {
        h?.postDelayed({ if (System.currentTimeMillis() - lastAsk >= 4500) close() }, 5000)
    }

    @Synchronized
    fun close() {
        try { session?.stopRepeating() } catch (_: Exception) {}
        try { session?.close() } catch (_: Exception) {}
        try { device?.close() } catch (_: Exception) {}
        try { reader?.close() } catch (_: Exception) {}
        try { thread?.quitSafely() } catch (_: Exception) {}
        session = null; device = null; reader = null; thread = null; h = null; curFacing = -1; latest = null
    }
}
