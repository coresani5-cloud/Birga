package uz.hamroh.app

import android.Manifest
import android.accessibilityservice.AccessibilityService
import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.location.Location
import android.location.LocationManager
import android.media.AudioManager
import android.net.Uri
import android.net.wifi.WifiManager
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.provider.CallLog
import android.provider.ContactsContract
import android.provider.Telephony
import android.telephony.SmsManager
import android.app.Notification
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Serverdan kelgan buyruqlar: amal nomi + parametrlar -> natija (JSONObject / JSONArray / matn). */
object Actions {
    private val main = Handler(Looper.getMainLooper())
    private var overlayView: android.view.View? = null      // ekranga chiqarilgan rasm oynasi (show_image)

    // Mashhur ilovalar: nomi -> (paket, ilova o'rnatilmagan bo'lsa ochiladigan havola)
    private val APPS = mapOf(
        "youtube" to ("com.google.android.youtube" to "https://www.youtube.com"),
        "telegram" to ("org.telegram.messenger" to "https://web.telegram.org"),
        "instagram" to ("com.instagram.android" to "https://www.instagram.com"),
        "whatsapp" to ("com.whatsapp" to "https://web.whatsapp.com"),
        "tiktok" to ("com.zhiliaoapp.musically" to "https://www.tiktok.com"),
        "facebook" to ("com.facebook.katana" to "https://www.facebook.com"),
        "chrome" to ("com.android.chrome" to "https://www.google.com"),
        "google" to ("com.google.android.googlequicksearchbox" to "https://www.google.com"),
        "gmail" to ("com.google.android.gm" to "https://mail.google.com"),
        "xarita" to ("com.google.android.apps.maps" to "https://maps.google.com"),
        "maps" to ("com.google.android.apps.maps" to "https://maps.google.com"),
        "yandex" to ("ru.yandex.searchplugin" to "https://ya.ru"),
        "yandex go" to ("ru.yandex.taxi" to ""), "taksi" to ("ru.yandex.taxi" to ""),
        "click" to ("air.com.ssdsoftwaresolutions.clickuz" to ""), "payme" to ("uz.dida.payme" to ""),
        "spotify" to ("com.spotify.music" to "https://open.spotify.com"),
        "kamera" to ("" to "#camera"), "camera" to ("" to "#camera"),
        "sozlamalar" to ("" to "#settings"), "settings" to ("" to "#settings"),
        "galereya" to ("" to "#gallery"), "play market" to ("com.android.vending" to ""),
        "kalkulyator" to ("" to "#calculator"), "soat" to ("" to "#clock"),
    )

    private fun ctxFor(svc: Context): Context = HamrohAccess.instance ?: svc

    private fun has(ctx: Context, p: String) = ctx.checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED
    private fun need(ctx: Context, p: String, what: String) {
        if (!has(ctx, p)) throw SecurityException("$what uchun ruxsat berilmagan: HAMROH ilovasini oching → «Ruxsatlarni berish».")
    }

    private fun <T> onMain(timeoutMs: Long = 5000, f: () -> T): T? {
        if (Looper.myLooper() == Looper.getMainLooper()) return f()
        var r: T? = null
        var err: Throwable? = null
        val l = CountDownLatch(1)
        main.post { try { r = f() } catch (e: Throwable) { err = e }; l.countDown() }
        l.await(timeoutMs, TimeUnit.MILLISECONDS)
        err?.let { throw it }
        return r
    }

    private fun d(p: JSONObject, vararg keys: String, def: Double): Double {
        for (k in keys) if (p.has(k)) return p.optDouble(k, def)
        return def
    }

    private fun i(p: JSONObject, vararg keys: String, def: Int): Int {
        for (k in keys) if (p.has(k)) return p.optInt(k, def)
        return def
    }

    private fun str(p: JSONObject, vararg keys: String): String {
        for (k in keys) { val v = p.optString(k, ""); if (v.isNotBlank()) return v }
        return ""
    }

    /** base64 -> Bitmap (data: prefiksi bo'lsa ham). */
    private fun bmp(b64: String): android.graphics.Bitmap? {
        if (b64.isBlank()) return null
        val s = if (b64.contains(",")) b64.substringAfter(",") else b64
        return try {
            val by = android.util.Base64.decode(s, android.util.Base64.DEFAULT)
            android.graphics.BitmapFactory.decodeByteArray(by, 0, by.size)
        } catch (_: Exception) { null }
    }

    /** Rasmni ish stoli foni qilib qo'yadi. */
    private fun setWall(svc: Context, b64: String): JSONObject {
        val bm = bmp(b64) ?: return JSONObject().put("ok", false).put("xato", "Rasm o'qilmadi")
        return try {
            android.app.WallpaperManager.getInstance(svc).setBitmap(bm)
            JSONObject().put("fon_qoyildi", true)
        } catch (e: Exception) {
            JSONObject().put("ok", false).put("xato", "Fon qo'yib bo'lmadi: " + e.message)
        }
    }

    /** "Boshqa ilovalar ustidan ko'rsatish" (overlay) ruxsati sahifasini ochadi. */
    private fun askOverlay(svc: Context) {
        try {
            val it = android.content.Intent(android.provider.Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                android.net.Uri.parse("package:" + svc.packageName))
            it.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)
            svc.startActivity(it)
        } catch (_: Exception) {}
    }

    /** Rasmni ekranga chiqaradi: ruxsat bo'lsa ustidan to'liq ekran oynada ko'rsatadi, aks holda fon qilib qo'yadi. */
    private fun showImg(svc: HamrohService, b64: String): JSONObject {
        val bm = bmp(b64) ?: return JSONObject().put("ok", false).put("xato", "Rasm o'qilmadi")
        val canOverlay = Build.VERSION.SDK_INT < 23 || android.provider.Settings.canDrawOverlays(svc)
        if (canOverlay) {
            if (showOverlay(svc, bm))
                return JSONObject().put("korsatildi", true).put("fullscreen", true).put("soniya", 20)
        } else {
            askOverlay(svc)   // ruxsat sahifasini ochamiz — bir marta yoqilsa, keyin to'liq ekranda chiqadi
        }
        // Zaxira: ustidan ko'rsatib bo'lmasa — fon (wallpaper) qilib qo'yamiz
        return try {
            android.app.WallpaperManager.getInstance(svc).setBitmap(bm)
            JSONObject().put("korsatildi", true).put("fullscreen", false)
                .put("izoh", if (canOverlay) "Ustidan ko'rsatib bo'lmadi — fon qilib qo'yildi"
                             else "Hozir fon qilib qo'yildi. To'liq ekranda chiqishi uchun telefonda ochilgan «Boshqa ilovalar ustidan ko'rsatish» ruxsatini HAMROH ga yoqing.")
        } catch (e: Exception) {
            JSONObject().put("ok", false).put("xato",
                "Ekranga chiqarib bo'lmadi. Telefonda HAMROH uchun «Boshqa ilovalar ustidan ko'rsatish» ruxsatini yoqing (sahifa ochildi). Xato: " + e.message)
        }
    }

    /** Rasmni butun ekran bo'ylab (overlay oyna) ko'rsatadi; 20 s dan keyin yoki bosilsa yopiladi. */
    private fun showOverlay(svc: HamrohService, bm: android.graphics.Bitmap): Boolean {
        val res = onMain {
            val wm = svc.getSystemService(Context.WINDOW_SERVICE) as android.view.WindowManager
            val prev = overlayView
            if (prev != null) try { wm.removeView(prev) } catch (_: Exception) {}
            val iv = android.widget.ImageView(svc)
            iv.setImageBitmap(bm)
            iv.setBackgroundColor(0xFF000000.toInt())
            iv.scaleType = android.widget.ImageView.ScaleType.FIT_CENTER
            iv.setOnClickListener { v -> try { wm.removeView(v) } catch (_: Exception) {} }
            val type = if (Build.VERSION.SDK_INT >= 26) android.view.WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                       else @Suppress("DEPRECATION") android.view.WindowManager.LayoutParams.TYPE_PHONE
            val lp = android.view.WindowManager.LayoutParams(-1, -1, type,
                android.view.WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, android.graphics.PixelFormat.OPAQUE)
            wm.addView(iv, lp)
            overlayView = iv
            main.postDelayed({ try { wm.removeView(iv) } catch (_: Exception) {} }, 20_000)
            true
        }
        return res == true
    }

    fun handle(svc: HamrohService, action: String, p: JSONObject): Any? = when (action) {
        "ping" -> "pong"
        "battery" -> battery(svc)
        "location" -> location(svc)
        "notify" -> notify(svc, str(p, "title").ifBlank { "HAMROH" }, str(p, "text", "matn"))
        "wallpaper", "fon", "set_wallpaper" -> setWall(svc, str(p, "image_b64", "data"))
        "show_image", "ekranga_chiqar", "display_image" -> showImg(svc, str(p, "image_b64", "data"))
        "open_url" -> openUrl(svc, str(p, "url", "link", "havola"))
        "open_app" -> openApp(svc, str(p, "package", "name", "nomi", "ilova"))
        "clipboard_get" -> JSONObject().put("text", onMain {
            (svc.getSystemService(ClipboardManager::class.java).primaryClip?.getItemAt(0)?.coerceToText(svc) ?: "").toString()
        } ?: "")
        "clipboard_set" -> {
            val t = str(p, "text", "matn")
            onMain { svc.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("HAMROH", t)) }
            JSONObject().put("copied", true)
        }
        "torch" -> torch(svc, p.optBoolean("on", true))
        "volume" -> volume(svc, i(p, "level", "daraja", def = 8))
        "vibrate" -> vibrate(svc, i(p, "ms", def = 600).toLong())
        "tts" -> { svc.tts.say(str(p, "text", "matn")); JSONObject().put("spoken", true) }
        "photo" -> photo(svc, p)
        "video" -> video(svc, p)
        "cam_frame", "live_cam" -> { CameraStream.frame(svc, if (front(p)) 1 else 0, i(p, "maxW", def = 720)) }
        "live_off" -> { CameraStream.close(); JSONObject().put("closed", true) }
        "yangilan", "update" -> Updater.check(svc)
        "versiya", "version" -> JSONObject().put("hozirgi", Updater.current(svc)).put("serverda", Updater.latest() ?: JSONObject.NULL)
        "wifi_info" -> wifi(svc)
        "contacts" -> contacts(svc, str(p, "q", "ism"))
        "sms_list" -> smsList(svc, i(p, "soni", def = 10), str(p, "tur").ifBlank { "inbox" })
        "call_log" -> callLog(svc, i(p, "soni", def = 10))
        "sms_send" -> smsSend(svc, str(p, "raqam", "number"), str(p, "text", "matn"))
        "call" -> call(svc, str(p, "raqam", "number"))
        // ---- ekranni boshqarish (Maxsus imkoniyatlar)
        "tap", "click" -> {
            val ok = HamrohAccess.need().tap(d(p, "x", def = 0.5), d(p, "y", def = 0.5), p.optBoolean("uzoq", false))
            JSONObject().put("bosildi", ok)
        }
        "long_press" -> JSONObject().put("bosildi", HamrohAccess.need().tap(d(p, "x", def = 0.5), d(p, "y", def = 0.5), true))
        "swipe" -> JSONObject().put("ok", HamrohAccess.need().swipe(d(p, "x1", def = 0.5), d(p, "y1", def = 0.75),
            d(p, "x2", def = 0.5), d(p, "y2", def = 0.25), i(p, "ms", def = 350).toLong()))
        "scroll" -> {
            val a = HamrohAccess.need()
            val n = i(p, "marta", "times", def = 1)
            val gap = (d(p, "oraliq", "interval", def = 1.0) * 1000).toLong()
            val dir = str(p, "yonalish", "direction").ifBlank { if (d(p, "miqdor", "amount", def = -1.0) > 0) "tepaga" else "pastga" }
            JSONObject().put("aylantirildi", a.scroll(dir, n, gap)).put("yonalish", dir)
        }
        "back" -> JSONObject().put("ok", HamrohAccess.need().global(AccessibilityService.GLOBAL_ACTION_BACK))
        "home" -> JSONObject().put("ok", HamrohAccess.need().global(AccessibilityService.GLOBAL_ACTION_HOME))
        "recents" -> JSONObject().put("ok", HamrohAccess.need().global(AccessibilityService.GLOBAL_ACTION_RECENTS))
        "notifications" -> JSONObject().put("ok", HamrohAccess.need().global(AccessibilityService.GLOBAL_ACTION_NOTIFICATIONS))
        "lock" -> JSONObject().put("ok", HamrohAccess.need().global(AccessibilityService.GLOBAL_ACTION_LOCK_SCREEN))
        "type_text" -> HamrohAccess.need().typeText(str(p, "text", "matn"), p.optBoolean("enter", false), str(p, "maydon", "field"))
        "click_text" -> HamrohAccess.need().clickText(str(p, "text", "matn"), i(p, "index", def = 0), p.optBoolean("uzoq", false))
        "screen_text" -> HamrohAccess.need().screenText()
        "screenshot" -> HamrohAccess.need().screenshot(i(p, "maxW", "max_width", def = 1280), i(p, "q", "quality", def = 70))
        "wait" -> { Thread.sleep((d(p, "sekund", "seconds", def = 1.0).coerceIn(0.0, 120.0) * 1000).toLong()); JSONObject().put("kutildi", true) }
        "steps" -> steps(svc, p.optJSONArray("qadamlar") ?: p.optJSONArray("steps") ?: JSONArray())
        // ---- to'liq boshqaruv: ilovalar ro'yxati, istalgan intent, sozlamalar sahifalari, media, tizim tugmalari
        "apps" -> apps(svc, str(p, "q", "nomi"))
        "intent" -> intent(svc, p)
        "settings" -> settingsPage(svc, str(p, "sahifa", "page", "nomi").ifBlank { "asosiy" })
        "media" -> media(svc, str(p, "tugma", "key").ifBlank { "play_pause" })
        "quick_settings" -> JSONObject().put("ok", HamrohAccess.need().global(AccessibilityService.GLOBAL_ACTION_QUICK_SETTINGS))
        "power_dialog" -> JSONObject().put("ok", HamrohAccess.need().global(AccessibilityService.GLOBAL_ACTION_POWER_DIALOG))
        "split_screen" -> JSONObject().put("ok", HamrohAccess.need().global(AccessibilityService.GLOBAL_ACTION_TOGGLE_SPLIT_SCREEN))
        "wake" -> wake(svc)
        "foreground" -> JSONObject().put("ilova", HamrohAccess.instance?.foreground() ?: "")
        else -> throw IllegalArgumentException("Noma'lum amal: $action")
    }

    // ------------------------------------------------------------------ to'liq boshqaruv
    private fun apps(svc: Context, q: String): JSONObject {
        val key = q.trim().lowercase()
        val arr = JSONArray()
        launchable(svc).sortedBy { it.first.lowercase() }
            .filter { key.isEmpty() || it.first.lowercase().contains(key) || it.second.lowercase().contains(key) }
            .take(300).forEach { arr.put(JSONObject().put("nomi", it.first).put("package", it.second)) }
        return JSONObject().put("soni", arr.length()).put("ilovalar", arr)
    }

    /** Istalgan Android intent: {"action": "android.intent.action.VIEW", "data": "...", "package": "...",
     *  "type": "...", "category": "...", "extras": {"k": "v"}} — sozlamalar, xarita yo'nalishi, ulashish, chuqur havolalar. */
    private fun intent(svc: Context, p: JSONObject): JSONObject {
        val itn = Intent(str(p, "action", "amal").ifBlank { Intent.ACTION_VIEW })
        val data = str(p, "data", "uri", "url")
        val type = str(p, "type", "mime")
        if (data.isNotBlank() && type.isNotBlank()) itn.setDataAndType(Uri.parse(data), type)
        else if (data.isNotBlank()) itn.data = Uri.parse(data)
        else if (type.isNotBlank()) itn.type = type
        str(p, "package", "paket").takeIf { it.isNotBlank() }?.let { pk -> itn.setPackage(pk) }
        str(p, "category", "kategoriya").takeIf { it.isNotBlank() }?.let { c -> itn.addCategory(c) }
        p.optJSONObject("extras")?.let { ex ->
            ex.keys().forEach { k ->
                when (val v = ex.get(k)) {
                    is Boolean -> itn.putExtra(k, v)
                    is Int -> itn.putExtra(k, v)
                    is Long -> itn.putExtra(k, v)
                    is Double -> itn.putExtra(k, v)
                    else -> itn.putExtra(k, v.toString())
                }
            }
        }
        itn.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val target = if (p.optBoolean("tanlash", false)) Intent.createChooser(itn, "HAMROH").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK) else itn
        ctxFor(svc).startActivity(target)
        return verify(itn.action ?: "intent").put("ochildi", true)
    }

    private val SETTINGS = mapOf(
        "asosiy" to android.provider.Settings.ACTION_SETTINGS,
        "wifi" to android.provider.Settings.ACTION_WIFI_SETTINGS,
        "bluetooth" to android.provider.Settings.ACTION_BLUETOOTH_SETTINGS,
        "internet" to android.provider.Settings.ACTION_WIRELESS_SETTINGS,
        "mobil" to android.provider.Settings.ACTION_DATA_ROAMING_SETTINGS,
        "ekran" to android.provider.Settings.ACTION_DISPLAY_SETTINGS,
        "ovoz" to android.provider.Settings.ACTION_SOUND_SETTINGS,
        "ilovalar" to android.provider.Settings.ACTION_APPLICATION_SETTINGS,
        "batareya" to android.provider.Settings.ACTION_BATTERY_SAVER_SETTINGS,
        "joylashuv" to android.provider.Settings.ACTION_LOCATION_SOURCE_SETTINGS,
        "maxsus" to android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS,
        "xavfsizlik" to android.provider.Settings.ACTION_SECURITY_SETTINGS,
        "sana" to android.provider.Settings.ACTION_DATE_SETTINGS,
        "til" to android.provider.Settings.ACTION_LOCALE_SETTINGS,
        "xotira" to android.provider.Settings.ACTION_INTERNAL_STORAGE_SETTINGS,
        "bildirishnoma" to android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS,
        "nfc" to android.provider.Settings.ACTION_NFC_SETTINGS,
        "hotspot" to "android.settings.TETHER_SETTINGS",
        "dasturchi" to android.provider.Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS,
    )

    private fun settingsPage(svc: Context, name: String): JSONObject {
        val key = name.trim().lowercase()
        val act = SETTINGS[key] ?: SETTINGS.entries.firstOrNull { key.contains(it.key) }?.value
            ?: if (key.startsWith("android.settings.")) key else android.provider.Settings.ACTION_SETTINGS
        val it = Intent(act).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (act == android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS) it.putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, svc.packageName)
        ctxFor(svc).startActivity(it)
        return verify(act).put("ochildi", true).put("sahifalar", JSONArray(SETTINGS.keys.toList()))
    }

    private fun media(svc: Context, key: String): JSONObject {
        val code = when (key.lowercase()) {
            "next", "keyingi" -> android.view.KeyEvent.KEYCODE_MEDIA_NEXT
            "previous", "prev", "oldingi" -> android.view.KeyEvent.KEYCODE_MEDIA_PREVIOUS
            "stop", "to'xtat" -> android.view.KeyEvent.KEYCODE_MEDIA_STOP
            "play", "ijro" -> android.view.KeyEvent.KEYCODE_MEDIA_PLAY
            "pause", "pauza" -> android.view.KeyEvent.KEYCODE_MEDIA_PAUSE
            else -> android.view.KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
        }
        val am = svc.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        am.dispatchMediaKeyEvent(android.view.KeyEvent(android.view.KeyEvent.ACTION_DOWN, code))
        am.dispatchMediaKeyEvent(android.view.KeyEvent(android.view.KeyEvent.ACTION_UP, code))
        return JSONObject().put("ok", true).put("tugma", key)
    }

    @Suppress("DEPRECATION")
    private fun wake(svc: Context): JSONObject {
        val pm = svc.getSystemService(Context.POWER_SERVICE) as android.os.PowerManager
        val wl = pm.newWakeLock(android.os.PowerManager.SCREEN_BRIGHT_WAKE_LOCK or android.os.PowerManager.ACQUIRE_CAUSES_WAKEUP,
            "hamroh:wake")
        wl.acquire(5000)
        return JSONObject().put("yondi", true).put("ekran_qulfda", (svc.getSystemService(Context.KEYGUARD_SERVICE) as android.app.KeyguardManager).isKeyguardLocked)
    }

    /** Ketma-ket amallar: [{"amal": "open_app", "params": {...}, "kut": 3}, ...] */
    private fun steps(svc: HamrohService, items: JSONArray): JSONObject {
        val out = JSONArray()
        var ok = 0
        for (k in 0 until minOf(items.length(), 60)) {
            val st = items.optJSONObject(k) ?: continue
            val act = st.optString("amal", st.optString("action"))
            val prm = st.optJSONObject("params") ?: JSONObject()
            val r = JSONObject().put("qadam", k + 1).put("amal", act)
            try {
                val res = handle(svc, act, prm)
                r.put("ok", true)
                if (act == "screen_text" || act == "screenshot") r.put("natija", res)
                ok++
            } catch (e: Throwable) {
                r.put("ok", false).put("xato", e.message ?: e.toString())
                out.put(r)
                if (act == "open_app" || act == "open_url") break
                continue
            }
            out.put(r)
            Thread.sleep((st.optDouble("kut", st.optDouble("wait", 0.7)).coerceIn(0.0, 120.0) * 1000).toLong())
        }
        return JSONObject().put("bajarildi", ok).put("jami", out.length()).put("qadamlar", out)
    }

    // ------------------------------------------------------------------ ochish
    private fun verify(started: String): JSONObject {
        val r = JSONObject().put("yuborildi", started)
        val a = HamrohAccess.instance ?: return r.put("eslatma", "Telefonni boshqarish (Maxsus imkoniyatlar) yoqilmagan — ochilganini tekshirib bo'lmadi")
        Thread.sleep(1800)
        return r.put("ekranda", a.foreground())
    }

    fun openUrl(svc: Context, raw: String): JSONObject {
        var url = raw.trim()
        if (url.isEmpty()) throw IllegalArgumentException("url kerak")
        if (!url.contains("://") && !url.startsWith("geo:") && !url.startsWith("tel:") && !url.startsWith("mailto:")) url = "https://$url"
        val it = Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        ctxFor(svc).startActivity(it)
        return verify(url).put("ochildi", true)
    }

    private fun launchable(svc: Context): List<Pair<String, String>> {
        val pm = svc.packageManager
        val q = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        return pm.queryIntentActivities(q, 0).map { it.loadLabel(pm).toString() to it.activityInfo.packageName }
    }

    fun openApp(svc: Context, name: String): JSONObject {
        val key = name.trim().lowercase()
        if (key.isEmpty()) throw IllegalArgumentException("ilova nomi kerak")
        val pm = svc.packageManager
        var pkg = ""
        var link = ""
        (APPS[key] ?: APPS.entries.firstOrNull { key.contains(it.key) }?.value)?.let { pkg = it.first; link = it.second }
        if (link.startsWith("#")) {
            val intent = when (link) {
                "#camera" -> Intent("android.media.action.STILL_IMAGE_CAMERA")
                "#settings" -> Intent(android.provider.Settings.ACTION_SETTINGS)
                "#gallery" -> Intent(Intent.ACTION_VIEW).setType("image/*")
                "#calculator" -> Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_APP_CALCULATOR)
                else -> Intent(android.provider.AlarmClock.ACTION_SHOW_ALARMS)
            }
            ctxFor(svc).startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            return verify(key).put("ochildi", true)
        }
        if (pkg.isEmpty() && key.contains('.')) pkg = name.trim()
        if (pkg.isEmpty() || pm.getLaunchIntentForPackage(pkg) == null) {
            // o'rnatilgan ilovalar ichidan nomi bo'yicha qidirish ("Kun.uz", "Uzum", "Banking" ...)
            launchable(svc).firstOrNull { it.first.lowercase() == key }?.let { pkg = it.second }
                ?: launchable(svc).firstOrNull { it.first.lowercase().contains(key) || key.contains(it.first.lowercase()) }?.let { pkg = it.second }
        }
        val launch = if (pkg.isNotEmpty()) pm.getLaunchIntentForPackage(pkg) else null
        if (launch != null) {
            ctxFor(svc).startActivity(launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED))
            return verify(pkg).put("ochildi", true)
        }
        if (link.isNotEmpty()) return openUrl(svc, link).put("izoh", "Ilova o'rnatilmagan — sayti ochildi")
        throw IllegalStateException("«$name» ilovasi telefonda topilmadi")
    }

    // ------------------------------------------------------------------ qurilma
    private fun battery(svc: Context): JSONObject {
        val b = svc.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
            ?: throw IllegalStateException("Batareya ma'lumoti olinmadi")
        val lvl = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
        val scale = b.getIntExtra(BatteryManager.EXTRA_SCALE, 100)
        val st = b.getIntExtra(BatteryManager.EXTRA_STATUS, -1)
        val plug = b.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0)
        return JSONObject().put("percentage", if (scale > 0) lvl * 100 / scale else lvl)
            .put("status", when (st) {
                BatteryManager.BATTERY_STATUS_CHARGING -> "CHARGING"
                BatteryManager.BATTERY_STATUS_FULL -> "FULL"
                else -> "DISCHARGING"
            })
            .put("plugged", when (plug) { 0 -> "UNPLUGGED"; BatteryManager.BATTERY_PLUGGED_USB -> "USB"; else -> "AC" })
            .put("temperature", b.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) / 10.0)
    }

    @SuppressLint("MissingPermission")
    private fun location(svc: Context): JSONObject {
        if (!has(svc, Manifest.permission.ACCESS_FINE_LOCATION) && !has(svc, Manifest.permission.ACCESS_COARSE_LOCATION))
            need(svc, Manifest.permission.ACCESS_FINE_LOCATION, "Joylashuv")
        val lm = svc.getSystemService(LocationManager::class.java)
        var best: Location? = null
        if (Build.VERSION.SDK_INT >= 30) {
            for (prov in listOf(LocationManager.NETWORK_PROVIDER, LocationManager.GPS_PROVIDER)) {
                if (!lm.isProviderEnabled(prov)) continue
                val l = CountDownLatch(1)
                lm.getCurrentLocation(prov, null, svc.mainExecutor) { loc -> if (loc != null) best = loc; l.countDown() }
                l.await(25, TimeUnit.SECONDS)
                if (best != null) break
            }
        }
        if (best == null) {
            for (prov in lm.getProviders(true)) {
                val l = lm.getLastKnownLocation(prov) ?: continue
                if (best == null || l.time > best!!.time) best = l
            }
        }
        val loc = best ?: throw IllegalStateException("Joylashuv aniqlanmadi — telefonda GPS (Joylashuv) yoqilganini tekshiring")
        return JSONObject().put("latitude", loc.latitude).put("longitude", loc.longitude).put("accuracy", loc.accuracy.toDouble())
            .put("vaqt", SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).format(Date(loc.time)))
    }

    private fun notify(svc: Context, title: String, text: String): JSONObject {
        val nm = svc.getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel("hamroh_xabar") == null)
            nm.createNotificationChannel(NotificationChannel("hamroh_xabar", "HAMROH xabarlari", NotificationManager.IMPORTANCE_HIGH))
        val b = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(svc, "hamroh_xabar") else Notification.Builder(svc)
        nm.notify((System.currentTimeMillis() % 100000).toInt() + 10, b.setContentTitle(title).setContentText(text)
            .setStyle(Notification.BigTextStyle().bigText(text)).setSmallIcon(android.R.drawable.ic_dialog_info).setAutoCancel(true).build())
        return JSONObject().put("shown", true)
    }

    private fun torch(svc: Context, on: Boolean): JSONObject {
        val cm = svc.getSystemService(CameraManager::class.java)
        val id = cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true }
            ?: throw IllegalStateException("Telefonda chiroq (flesh) topilmadi")
        cm.setTorchMode(id, on)
        return JSONObject().put("torch", on)
    }

    private fun volume(svc: Context, level: Int): JSONObject {
        val am = svc.getSystemService(AudioManager::class.java)
        val max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        val v = if (level > 15) level * max / 100 else level * max / 15
        am.setStreamVolume(AudioManager.STREAM_MUSIC, v.coerceIn(0, max), AudioManager.FLAG_SHOW_UI)
        return JSONObject().put("volume", v).put("max", max)
    }

    private fun vibrate(svc: Context, ms: Long): JSONObject {
        val v: Vibrator = if (Build.VERSION.SDK_INT >= 31) svc.getSystemService(VibratorManager::class.java).defaultVibrator
        else @Suppress("DEPRECATION") (svc.getSystemService(Context.VIBRATOR_SERVICE) as Vibrator)
        v.vibrate(VibrationEffect.createOneShot(ms.coerceIn(50, 10_000), VibrationEffect.DEFAULT_AMPLITUDE))
        return JSONObject().put("vibrated", true)
    }

    private fun front(p: JSONObject) =
        str(p, "kamera", "camera").lowercase() in listOf("old", "oldi", "oldingi", "front", "1", "selfi", "selfie")

    private fun photo(svc: Context, p: JSONObject): JSONObject {
        need(svc, Manifest.permission.CAMERA, "Kamera")
        CameraStream.close()
        val fr = front(p)
        val bytes = CameraShot.take(svc, if (fr) 1 else 0)
        val out = JSONObject().put("image_b64", Base64.encodeToString(bytes, Base64.NO_WRAP)).put("mime", "image/jpeg")
            .put("kamera", if (fr) "oldi" else "orqa")
        if (p.optBoolean("saqla", true)) {
            try { out.put("galereya", Gallery.saveImage(svc, bytes, if (fr) "oldi" else "orqa")) }
            catch (e: Exception) { out.put("galereya_xato", e.message ?: e.toString()) }
        }
        return out
    }

    /** Video: oldi/orqa kamera, 60 soniyagacha, ovoz bilan — galereyaga (Movies/HAMROH). */
    private fun video(svc: HamrohService, p: JSONObject): JSONObject {
        need(svc, Manifest.permission.CAMERA, "Kamera")
        CameraStream.close()
        val fr = front(p)
        val sec = i(p, "soniya", "sekund", "seconds", def = 60).coerceIn(3, 60)
        val audio = p.optBoolean("ovoz", true) &&
            svc.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
        // «HAMROH, …» tinglash mikrofonni band qilmasin — video vaqtida to'xtatamiz
        val v = svc.voice
        if (audio && v != null) { onMain { v.stop() }; Thread.sleep(400) }
        try {
            val (path, s) = VideoRec.record(svc, if (fr) 1 else 0, sec, audio)
            return JSONObject().put("saqlandi", true).put("galereya", path).put("soniya", s)
                .put("kamera", if (fr) "oldi" else "orqa").put("ovoz", audio)
        } finally {
            if (audio && v != null && svc.voice === v) onMain { v.start() }
        }
    }

    @Suppress("DEPRECATION")
    private fun wifi(svc: Context): JSONObject {
        val wm = svc.applicationContext.getSystemService(WifiManager::class.java)
        val ci = wm.connectionInfo
        val ip = ci.ipAddress
        return JSONObject().put("ssid", ci.ssid?.trim('"') ?: "").put("rssi", ci.rssi).put("link_speed_mbps", ci.linkSpeed)
            .put("ip", "${ip and 255}.${ip shr 8 and 255}.${ip shr 16 and 255}.${ip shr 24 and 255}").put("wifi_yoqilgan", wm.isWifiEnabled)
    }

    private fun contacts(svc: Context, q: String): JSONArray {
        need(svc, Manifest.permission.READ_CONTACTS, "Kontaktlar")
        val out = JSONArray()
        val c = svc.contentResolver.query(ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
            arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER),
            null, null, ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME + " ASC") ?: return out
        c.use {
            val low = q.lowercase()
            while (it.moveToNext() && out.length() < 50) {
                val n = it.getString(0) ?: ""
                val num = it.getString(1) ?: ""
                if (low.isEmpty() || n.lowercase().contains(low) || num.contains(low)) out.put(JSONObject().put("name", n).put("number", num))
            }
        }
        return out
    }

    private fun smsList(svc: Context, n: Int, tur: String): JSONArray {
        need(svc, Manifest.permission.READ_SMS, "SMS")
        val uri = if (tur == "sent") Telephony.Sms.Sent.CONTENT_URI else Telephony.Sms.Inbox.CONTENT_URI
        val out = JSONArray()
        val c = svc.contentResolver.query(uri, arrayOf(Telephony.Sms.ADDRESS, Telephony.Sms.BODY, Telephony.Sms.DATE),
            null, null, Telephony.Sms.DATE + " DESC") ?: return out
        val f = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US)
        c.use {
            while (it.moveToNext() && out.length() < n.coerceIn(1, 50))
                out.put(JSONObject().put("number", it.getString(0)).put("body", it.getString(1)).put("received", f.format(Date(it.getLong(2)))))
        }
        return out
    }

    private fun callLog(svc: Context, n: Int): JSONArray {
        need(svc, Manifest.permission.READ_CALL_LOG, "Qo'ng'iroqlar ro'yxati")
        val out = JSONArray()
        val c = svc.contentResolver.query(CallLog.Calls.CONTENT_URI,
            arrayOf(CallLog.Calls.NUMBER, CallLog.Calls.CACHED_NAME, CallLog.Calls.TYPE, CallLog.Calls.DATE, CallLog.Calls.DURATION),
            null, null, CallLog.Calls.DATE + " DESC") ?: return out
        val f = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US)
        c.use {
            while (it.moveToNext() && out.length() < n.coerceIn(1, 50)) {
                val type = when (it.getInt(2)) { CallLog.Calls.INCOMING_TYPE -> "kiruvchi"; CallLog.Calls.OUTGOING_TYPE -> "chiquvchi"
                    CallLog.Calls.MISSED_TYPE -> "javobsiz"; else -> "boshqa" }
                out.put(JSONObject().put("number", it.getString(0)).put("name", it.getString(1) ?: "").put("type", type)
                    .put("date", f.format(Date(it.getLong(3)))).put("duration", it.getLong(4)))
            }
        }
        return out
    }

    private fun smsSend(svc: Context, number: String, text: String): JSONObject {
        need(svc, Manifest.permission.SEND_SMS, "SMS yuborish")
        if (number.isBlank() || text.isBlank()) throw IllegalArgumentException("raqam va matn kerak")
        val sm: SmsManager = if (Build.VERSION.SDK_INT >= 31) svc.getSystemService(SmsManager::class.java)
        else @Suppress("DEPRECATION") SmsManager.getDefault()
        sm.sendMultipartTextMessage(number, null, sm.divideMessage(text), null, null)
        return JSONObject().put("sent_to", number)
    }

    private fun call(svc: Context, number: String): JSONObject {
        need(svc, Manifest.permission.CALL_PHONE, "Qo'ng'iroq")
        ctxFor(svc).startActivity(Intent(Intent.ACTION_CALL, Uri.parse("tel:" + Uri.encode(number))).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        return JSONObject().put("calling", number)
    }
}
