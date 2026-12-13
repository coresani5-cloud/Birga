package uz.mudir.app

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.PixelFormat
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.graphics.Path
import android.graphics.Rect
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.util.Base64
import android.view.Display
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * "Maxsus imkoniyatlar" xizmati — telefonni boshqarish: ekranga bosish, aylantirish (scroll), matn yozish,
 * ekrandagi yozuvlarni o'qish, skrinshot, "orqaga"/"bosh ekran". Ilova va saytlarni orqa fondan ochish ham shu orqali.
 */
class MudirAccess : AccessibilityService() {
    companion object {
        @Volatile var instance: MudirAccess? = null
        const val HINT = "Telefonni boshqarish yoqilmagan: telefon Sozlamalari → Maxsus imkoniyatlar → O'rnatilgan ilovalar → " +
            "MUDIR → Yoqish. (Samsung/Android 13+: yoqib bo'lmasa — Sozlamalar → Ilovalar → MUDIR → ⋮ → " +
            "«Cheklangan sozlamalarga ruxsat berish», keyin qayta urinib ko'ring.)"

        fun need(): MudirAccess = instance ?: throw IllegalStateException(HINT)
    }

    private val main = Handler(Looper.getMainLooper())
    @Volatile var currentPackage: String = ""

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
        Cfg.init(this)
        // Xizmatni "old planda" ishga tushirish (mikrofon/kamera ruxsati ishlashi uchun) — ko'rinmas oyna orqali.
        if (MudirService.instance == null) {
            try {
                startActivity(Intent(this, StarterActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            } catch (_: Exception) {
                MudirService.start(this)
            }
        }
        Bus.set()
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        if (event?.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
            event.packageName?.let { currentPackage = it.toString() }
        }
    }

    override fun onInterrupt() {}

    override fun onUnbind(intent: Intent?): Boolean {
        instance = null
        Bus.set()
        return super.onUnbind(intent)
    }

    override fun onDestroy() {
        instance = null
        super.onDestroy()
    }

    // ------------------------------------------------------------------ ishorat (gesture)
    private fun gesture(path: Path, durationMs: Long): Boolean {
        val d = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(path, 0, durationMs.coerceIn(1, 59_000)))
            .build()
        val latch = CountDownLatch(1)
        var ok = false
        main.post {
            val sent = dispatchGesture(d, object : GestureResultCallback() {
                override fun onCompleted(gestureDescription: GestureDescription?) { ok = true; latch.countDown() }
                override fun onCancelled(gestureDescription: GestureDescription?) { latch.countDown() }
            }, null)
            if (!sent) latch.countDown()
        }
        latch.await(durationMs + 4000, TimeUnit.MILLISECONDS)
        return ok
    }

    private fun screen(): Pair<Int, Int> {
        val m = resources.displayMetrics
        return Pair(m.widthPixels, m.heightPixels)
    }

    /** x, y — piksel yoki 0..1 oralig'ida ulush (0.5 = o'rtasi). */
    private fun px(v: Double, total: Int): Float = (if (v in 0.0..1.0) v * total else v).toFloat()

    fun tap(x: Double, y: Double, longPress: Boolean = false): Boolean {
        val (w, h) = screen()
        val p = Path().apply { moveTo(px(x, w), px(y, h)) }
        return gesture(p, if (longPress) 800 else 60)
    }

    fun swipe(x1: Double, y1: Double, x2: Double, y2: Double, ms: Long = 350): Boolean {
        val (w, h) = screen()
        val p = Path().apply { moveTo(px(x1, w), px(y1, h)); lineTo(px(x2, w), px(y2, h)) }
        return gesture(p, ms)
    }

    /** yonalish: pastga (keyingi reels/video, ro'yxat pastga), tepaga, chapga, ongga. */
    fun scroll(direction: String, times: Int, gapMs: Long): Int {
        var done = 0
        repeat(times.coerceIn(1, 200)) { i ->
            val ok = when (direction.lowercase()) {
                "tepaga", "up", "yuqoriga", "oldingi" -> swipe(0.5, 0.30, 0.5, 0.78, 300)
                "chapga", "left" -> swipe(0.85, 0.5, 0.15, 0.5, 300)
                "ongga", "o'ngga", "right" -> swipe(0.15, 0.5, 0.85, 0.5, 300)
                else -> swipe(0.5, 0.78, 0.5, 0.25, 300)
            }
            if (ok) done++
            if (i < times - 1) Thread.sleep(gapMs.coerceIn(0, 600_000))
        }
        return done
    }

    fun global(action: Int): Boolean = performGlobalAction(action)

    // ------------------------------------------------------------------ ekrandagi elementlar
    private fun roots(): List<AccessibilityNodeInfo> {
        val out = mutableListOf<AccessibilityNodeInfo>()
        try {
            windows?.forEach { w -> w.root?.let { out.add(it) } }
        } catch (_: Exception) {}
        if (out.isEmpty()) rootInActiveWindow?.let { out.add(it) }
        return out
    }

    private fun walk(n: AccessibilityNodeInfo?, depth: Int = 0, f: (AccessibilityNodeInfo) -> Boolean): Boolean {
        if (n == null || depth > 60) return false
        if (f(n)) return true
        for (i in 0 until n.childCount) if (walk(n.getChild(i), depth + 1, f)) return true
        return false
    }

    private fun label(n: AccessibilityNodeInfo): String =
        (n.text?.toString() ?: "").ifBlank { n.contentDescription?.toString() ?: "" }.trim()

    fun findText(text: String, index: Int = 0): AccessibilityNodeInfo? {
        val q = text.trim().lowercase()
        val exact = mutableListOf<AccessibilityNodeInfo>()
        val partial = mutableListOf<AccessibilityNodeInfo>()
        for (r in roots()) walk(r) { n ->
            val l = label(n).lowercase()
            if (l.isNotEmpty() && n.isVisibleToUser) {
                if (l == q) exact.add(n) else if (l.contains(q)) partial.add(n)
            }
            false
        }
        return (exact + partial).getOrNull(index)
    }

    fun clickNode(n: AccessibilityNodeInfo, long: Boolean = false): Boolean {
        var c: AccessibilityNodeInfo? = n
        var hops = 0
        while (c != null && hops < 8) {
            if (if (long) c.isLongClickable else c.isClickable) {
                if (c.performAction(if (long) AccessibilityNodeInfo.ACTION_LONG_CLICK else AccessibilityNodeInfo.ACTION_CLICK)) return true
            }
            c = c.parent
            hops++
        }
        val r = Rect()
        n.getBoundsInScreen(r)
        return tap(r.exactCenterX().toDouble().coerceAtLeast(1.01), r.exactCenterY().toDouble().coerceAtLeast(1.01), long)
    }

    fun clickText(text: String, index: Int = 0, long: Boolean = false): JSONObject {
        val n = findText(text, index) ?: throw IllegalStateException("Ekranda «$text» topilmadi. Avval screen_text bilan ekranni ko'ring.")
        val ok = clickNode(n, long)
        return JSONObject().put("bosildi", label(n)).put("ok", ok)
    }

    private fun editable(): AccessibilityNodeInfo? {
        for (r in roots()) {
            r.findFocus(AccessibilityNodeInfo.FOCUS_INPUT)?.let { if (it.isEditable) return it }
        }
        var found: AccessibilityNodeInfo? = null
        for (r in roots()) if (walk(r) { n -> if (n.isEditable && n.isVisibleToUser) { found = n; true } else false }) break
        return found
    }

    fun typeText(text: String, enter: Boolean, field: String?): JSONObject {
        var n: AccessibilityNodeInfo? = null
        if (!field.isNullOrBlank()) {
            findText(field)?.let { clickNode(it); Thread.sleep(400) }
        }
        n = editable()
        if (n == null) throw IllegalStateException("Yozish maydoni topilmadi — avval maydonga bosing (click_text yoki tap).")
        n.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
        val args = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text)
        }
        val ok = n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
        var sent = false
        if (enter) {
            Thread.sleep(300)
            if (Build.VERSION.SDK_INT >= 30) {
                sent = editable()?.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.id) == true
            }
            if (!sent) {
                for (w in listOf("Send", "Отправить", "Yuborish", "Jo'natish", "Отпр")) {
                    val b = findText(w)
                    if (b != null && clickNode(b)) { sent = true; break }
                }
            }
        }
        return JSONObject().put("yozildi", ok).put("enter", sent)
    }

    fun screenText(limit: Int = 250): JSONObject {
        val items = JSONArray()
        val r = Rect()
        for (root in roots()) walk(root) { n ->
            val l = label(n)
            if (l.isNotEmpty() && n.isVisibleToUser) {
                n.getBoundsInScreen(r)
                val o = JSONObject().put("t", l.take(200)).put("x", r.centerX()).put("y", r.centerY())
                if (n.isClickable) o.put("bosiladi", true)
                if (n.isEditable) o.put("maydon", true)
                items.put(o)
            }
            items.length() >= limit
        }
        val (w, h) = screen()
        return JSONObject().put("ilova", rootInActiveWindow?.packageName?.toString() ?: currentPackage)
            .put("ekran", "${w}x$h").put("elementlar", items)
    }

    fun foreground(): String = rootInActiveWindow?.packageName?.toString() ?: currentPackage

    private var overlay: View? = null

    /** Ekranga rasm (va matn) chiqarish — Maxsus imkoniyatlar oynasi (boshqa ruxsatsiz); bosilsa yoki `secs` dan keyin yopiladi. */
    fun showImage(b64: String, caption: String, secs: Int): JSONObject {
        val bytes = Base64.decode(b64, Base64.DEFAULT)
        val bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.size) ?: throw IllegalStateException("Rasm o'qilmadi")
        val latch = CountDownLatch(1)
        var err = ""
        main.post {
            try {
                hideImage()
                val wm = getSystemService(WindowManager::class.java)
                val box = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setBackgroundColor(Color.BLACK)
                    addView(ImageView(this@MudirAccess).apply {
                        setImageBitmap(bmp); adjustViewBounds = true; scaleType = ImageView.ScaleType.FIT_CENTER
                    }, LinearLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, 0, 1f))
                    if (caption.isNotBlank()) addView(TextView(this@MudirAccess).apply {
                        text = caption; setTextColor(Color.WHITE); textSize = 20f; gravity = Gravity.CENTER; setPadding(32, 24, 32, 48)
                    })
                    setOnClickListener { hideImage() }
                }
                val lp = WindowManager.LayoutParams(WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
                    WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                    WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON,
                    PixelFormat.TRANSLUCENT)
                wm.addView(box, lp)
                overlay = box
                if (secs > 0) main.postDelayed({ if (overlay === box) hideImage() }, secs * 1000L)
            } catch (e: Exception) { err = e.toString() }
            latch.countDown()
        }
        latch.await(5, TimeUnit.SECONDS)
        if (err.isNotEmpty()) throw IllegalStateException("Rasm chiqmadi: $err")
        return JSONObject().put("korsatildi", true).put("soniya", secs)
    }

    fun hideImage() {
        val v = overlay ?: return
        overlay = null
        try { getSystemService(WindowManager::class.java).removeView(v) } catch (_: Exception) {}
    }

    fun screenshot(maxW: Int = 1280, quality: Int = 70): JSONObject {
        if (Build.VERSION.SDK_INT < 30) throw IllegalStateException("Skrinshot Android 11 va undan yuqorida ishlaydi")
        val latch = CountDownLatch(1)
        var bmp: Bitmap? = null
        var err = ""
        takeScreenshot(Display.DEFAULT_DISPLAY, mainExecutor, object : TakeScreenshotCallback {
            override fun onSuccess(result: ScreenshotResult) {
                try {
                    val hb = result.hardwareBuffer
                    val hw = Bitmap.wrapHardwareBuffer(hb, result.colorSpace)
                    bmp = hw?.copy(Bitmap.Config.ARGB_8888, false)
                    hb.close()
                } catch (e: Exception) { err = e.toString() }
                latch.countDown()
            }

            override fun onFailure(errorCode: Int) { err = "kod $errorCode"; latch.countDown() }
        })
        latch.await(10, TimeUnit.SECONDS)
        var b = bmp ?: throw IllegalStateException("Skrinshot olinmadi ($err)")
        if (b.width > maxW) b = Bitmap.createScaledBitmap(b, maxW, b.height * maxW / b.width, true)
        val out = ByteArrayOutputStream()
        b.compress(Bitmap.CompressFormat.JPEG, quality.coerceIn(20, 95), out)
        return JSONObject().put("image_b64", Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)).put("mime", "image/jpeg")
    }
}
