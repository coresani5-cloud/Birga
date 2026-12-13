package uz.hamroh.app

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.ImageView
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** Asosiy oyna: ulash kodi, holat va bir martalik sozlash qadamlari. */
class MainActivity : Activity() {
    private lateinit var status: TextView
    private lateinit var code: TextView
    private lateinit var voiceNote: TextView
    private lateinit var accessBtn: Button
    private lateinit var permBtn: Button
    private lateinit var batBtn: Button
    private lateinit var voiceBox: CheckBox

    private val bg = Color.parseColor("#0B1220")
    private val card = Color.parseColor("#141D2E")
    private val accent = Color.parseColor("#5EEAD4")
    private val text = Color.parseColor("#E6EDF7")
    private val dim = Color.parseColor("#93A1B5")

    private val perms: Array<String> by lazy {
        val l = mutableListOf(
            Manifest.permission.RECORD_AUDIO, Manifest.permission.CAMERA, Manifest.permission.ACCESS_FINE_LOCATION,
            Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.READ_CONTACTS, Manifest.permission.READ_SMS,
            Manifest.permission.SEND_SMS, Manifest.permission.READ_CALL_LOG, Manifest.permission.CALL_PHONE,
        )
        if (Build.VERSION.SDK_INT >= 33) l.add(Manifest.permission.POST_NOTIFICATIONS)
        if (Build.VERSION.SDK_INT < 29) l.add(Manifest.permission.WRITE_EXTERNAL_STORAGE)
        l.toTypedArray()
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun tv(s: String, size: Float = 15f, color: Int = text, bold: Boolean = false) = TextView(this).apply {
        this.text = s; textSize = size; setTextColor(color)
        if (bold) typeface = Typeface.DEFAULT_BOLD
        setPadding(0, dp(4), 0, dp(4))
    }

    private fun btn(s: String, onClick: () -> Unit) = Button(this).apply {
        this.text = s; isAllCaps = false; textSize = 15f; setTextColor(Color.parseColor("#04211D"))
        background = GradientDrawable().apply { cornerRadius = dp(12).toFloat(); setColor(accent) }
        setOnClickListener { onClick() }
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
            .apply { topMargin = dp(8) }
    }

    private fun box(vararg views: View) = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(16), dp(14), dp(16), dp(14))
        background = GradientDrawable().apply { cornerRadius = dp(16).toFloat(); setColor(card) }
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
            .apply { topMargin = dp(12) }
        views.forEach { addView(it) }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Cfg.init(this)
        window.statusBarColor = bg
        status = tv(Bus.status, 15f, text)
        code = tv("", 40f, accent, true).apply { gravity = Gravity.CENTER; letterSpacing = 0.12f }
        voiceNote = tv("", 13f, dim)
        accessBtn = btn("1. Telefonni boshqarishni yoqish") { openAccessibility() }
        permBtn = btn("2. Ruxsatlarni berish") { requestPermissions(perms, 7) }
        batBtn = btn("3. Uxlab qolmasligi uchun (batareya)") { askBattery() }
        voiceBox = CheckBox(this).apply {
            this.text = "«HAMROH, …» deb ovoz bilan chaqirish"; setTextColor(this@MainActivity.text); isChecked = Cfg.voice
            setOnCheckedChangeListener { _, on -> Cfg.voice = on; startService(Intent(this@MainActivity, HamrohService::class.java).putExtra("ovoz", true)) }
        }

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(10), dp(18), dp(28))
            setBackgroundColor(bg)
            addView(tv("Bir martalik sozlash — 3 ta tugmani ketma-ket bosing", 17f, text, true))
            addView(tv("Hammasi ✅ bo'lgach HAMROH telefonda ilova ochadi, reels aylantiradi, Telegram'da yozadi, rasm oladi.", 13f, dim))
            addView(box(accessBtn, permBtn, batBtn, voiceBox, voiceNote))
            addView(box(tv("Holat", 13f, dim), status, code,
                tv("Odatda telefon o'zi ulanadi (ilovaga kirgan bo'lsangiz). Agar kod ko'rinsa va ulanmasa — HAMROH'ni oching: Telefon va noutbuk → «Qurilma ulash» ro'yxatidan shu qurilmani bir bosib ulang.", 13f, dim)))
            addView(btn("HAMROH'ni ochish  →") { showWeb(true) })
            addView(box(tv("Yangilanish", 13f, dim), tv("", 13f, text).also { updTv = it },
                tv("Ilova yangi versiyani o'zi tekshirib, o'zi o'rnatadi (har 5 daqiqada). Birinchi marta Android «Noma'lum ilovalarni o'rnatish» ruxsatini so'raydi — HAMROH uchun yoqing.", 12f, dim),
                btn("Yangilanishni hozir tekshirish") {
                    updTv?.text = "Tekshirilmoqda…"
                    Thread {
                        val r = Updater.check(this@MainActivity)
                        runOnUiThread {
                            updTv?.text = when {
                                r.optBoolean("yangilanmoqda") -> "Yangi versiya o'rnatilmoqda…"
                                r.has("xato") -> "⚠️ " + r.optString("xato")
                                else -> "✅ Eng yangi versiya o'rnatilgan (v1." + r.optLong("hozirgi") + ")"
                            }
                        }
                    }.start()
                }))
            addView(box(tv("Server", 13f, dim), tv(Cfg.server, 13f, text).also { serverTv = it },
                Button(this@MainActivity).apply {
                    this.text = "Server manzilini o'zgartirish"; isAllCaps = false; setOnClickListener { editServer() }
                },
                Button(this@MainActivity).apply {
                    this.text = "Qayta ulash (yangi kod)"; isAllCaps = false
                    setOnClickListener {
                        AlertDialog.Builder(this@MainActivity).setMessage("Bu qurilma uzilib, yangi ulash kodi chiqadi. Davom etilsinmi?")
                            .setPositiveButton("Ha") { _, _ -> Cfg.secret = ""; Cfg.pairCode = ""; restartService() }
                            .setNegativeButton("Yo'q", null).show()
                    }
                }))
        }
        setupView = ScrollView(this).apply { setBackgroundColor(bg); addView(root) }
        web = makeWeb()
        toggle = Button(this).apply {
            isAllCaps = false; textSize = 13f; setTextColor(this@MainActivity.text)
            background = GradientDrawable().apply { cornerRadius = dp(10).toFloat(); setColor(card) }
            setOnClickListener { showWeb(setupView.visibility == View.VISIBLE) }
        }
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(14), dp(10), dp(14), dp(8)); setBackgroundColor(bg)
            addView(ImageView(this@MainActivity).apply {
                setImageResource(R.mipmap.ic_launcher)
                layoutParams = LinearLayout.LayoutParams(dp(40), dp(40))
            })
            addView(tv("  HAMROH  v" + BuildConfigLite.version(this@MainActivity), 22f, accent, true).apply {
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            })
            addView(toggle)
        }
        val full = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f)
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(bg)
            addView(header)
            addView(setupView, full)
            addView(web, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))
        })
        // Ilova ochilishi bilan darhol asosiy panel (HAMROH — zarrachali yuz, suhbat). Sozlash ⚙ tugmasi ichida.
        showWeb(true)
        HamrohService.start(this)
        Bus.listener = Runnable { refresh() }
    }

    private lateinit var setupView: ScrollView
    private lateinit var web: WebView
    private lateinit var toggle: Button
    private var webLoaded = false
    private var customView: View? = null                    // HTML to'liq-ekran (jonli boshqaruv)
    private var customCb: WebChromeClient.CustomViewCallback? = null

    private fun showWeb(on: Boolean) {
        setupView.visibility = if (on) View.GONE else View.VISIBLE
        web.visibility = if (on) View.VISIBLE else View.GONE
        toggle.text = if (on) "⚙ Sozlash" else "HAMROH →"
        if (on && !webLoaded) { webLoaded = true; web.loadUrl(webUrl()) }
    }

    /** Ilova shu telefonning ichki kodini havola orqali saytga beradi (?ulan=KOD) — kirilgan sessiyada
     *  qurilma o'zi ulanadi, kod yozish shart emas. Xizmat ham shu kodni ishlatadi (pairCode). */
    private fun webUrl(): String {
        val base = Cfg.server.trimEnd('/') + "/"
        if (Cfg.secret.isEmpty()) {
            if (Cfg.pairCode.isEmpty()) {
                val abc = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
                val r = java.security.SecureRandom()
                Cfg.pairCode = (1..6).map { abc[r.nextInt(abc.length)] }.joinToString("")
            }
            return base + "?ulan=" + Cfg.pairCode
        }
        return base
    }

    @Suppress("SetJavaScriptEnabled")
    private fun makeWeb() = WebView(this).apply {
        setBackgroundColor(bg)
        settings.javaScriptEnabled = true
        settings.domStorageEnabled = true
        settings.databaseEnabled = true
        settings.mediaPlaybackRequiresUserGesture = false
        settings.allowFileAccess = false
        val host = Uri.parse(Cfg.server).host
        webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                if (req.url.host == host) return false
                try { startActivity(Intent(Intent.ACTION_VIEW, req.url)) } catch (_: Exception) {}
                return true
            }
        }
        webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                // mikrofon/kamera: faqat o'z saytimizga va ilova ruxsati berilgan bo'lsa
                if (request.origin.host == host) request.grant(request.resources) else request.deny()
            }
            // HTML to'liq-ekran (jonli boshqaruvda ekran qurilmadagidek butun ekranni egallasin)
            override fun onShowCustomView(view: View, callback: CustomViewCallback) {
                if (customView != null) { callback.onCustomViewHidden(); return }
                customView = view; customCb = callback
                (window.decorView as android.widget.FrameLayout).addView(view,
                    android.widget.FrameLayout.LayoutParams(-1, -1))
                web.visibility = View.GONE
                @Suppress("DEPRECATION")
                window.decorView.systemUiVisibility = (View.SYSTEM_UI_FLAG_FULLSCREEN
                    or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    or View.SYSTEM_UI_FLAG_LAYOUT_STABLE)
            }
            override fun onHideCustomView() {
                val v = customView ?: return
                (window.decorView as android.widget.FrameLayout).removeView(v)
                customView = null
                customCb?.onCustomViewHidden(); customCb = null
                web.visibility = View.VISIBLE
                @Suppress("DEPRECATION")
                window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LAYOUT_STABLE
            }
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        when {
            customView != null -> web.evaluateJavascript("document.exitFullscreen&&document.exitFullscreen()", null)
            web.visibility == View.VISIBLE && web.canGoBack() -> web.goBack()
            setupView.visibility == View.VISIBLE && webLoaded -> showWeb(true)
            else -> @Suppress("DEPRECATION") super.onBackPressed()
        }
    }

    private var serverTv: TextView? = null
    private var updTv: TextView? = null

    override fun onResume() {
        super.onResume()
        Bus.listener = Runnable { refresh() }
        HamrohService.start(this)            // old planda ishga tushirish: mikrofon/kamera turlari shu paytda ruxsat etiladi
        refresh()
    }

    override fun onDestroy() {
        if (Bus.listener != null) Bus.listener = null
        super.onDestroy()
    }

    private fun accessOn(): Boolean {
        if (HamrohAccess.instance != null) return true
        val list = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: return false
        return list.contains(ComponentName(this, HamrohAccess::class.java).flattenToString())
    }

    private fun permsOk() = perms.all { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

    private fun batteryOk() = getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(packageName)

    private fun mark(b: Button, ok: Boolean, label: String) {
        b.text = (if (ok) "✅ " else "") + label
        (b.background as? GradientDrawable)?.setColor(if (ok) Color.parseColor("#1F2A3D") else accent)
        b.setTextColor(if (ok) text else Color.parseColor("#04211D"))
    }

    private fun refresh() {
        status.text = Bus.status
        code.text = Bus.code
        code.visibility = if (Bus.code.isEmpty()) View.GONE else View.VISIBLE
        voiceNote.text = Bus.voiceNote
        serverTv?.text = Cfg.server
        if (Updater.note.isNotEmpty()) updTv?.text = Updater.note
        mark(accessBtn, accessOn(), "1. Telefonni boshqarishni yoqish")
        mark(permBtn, permsOk(), "2. Ruxsatlarni berish")
        mark(batBtn, batteryOk(), "3. Uxlab qolmasligi uchun (batareya)")
    }

    private fun openAccessibility() {
        AlertDialog.Builder(this)
            .setTitle("Telefonni boshqarish")
            .setMessage("Ochilgan oynada: «O'rnatilgan ilovalar» (Installed apps) → HAMROH → Yoqish → Ruxsat berish.\n\n" +
                "Samsung va Android 13+: «Cheklangan sozlama» deb yoqilmasa — Sozlamalar → Ilovalar → HAMROH → yuqoridagi ⋮ → " +
                "«Cheklangan sozlamalarga ruxsat berish», keyin qayta yoqing.")
            .setPositiveButton("Ochish") { _, _ ->
                startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
            }
            .setNeutralButton("Ilova sozlamalari") { _, _ ->
                startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName")))
            }
            .show()
    }

    private fun askBattery() {
        try {
            startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName")))
        } catch (_: Exception) {
            startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        }
    }

    private fun editServer() {
        val e = EditText(this).apply { setText(Cfg.server); inputType = InputType.TYPE_TEXT_VARIATION_URI }
        AlertDialog.Builder(this).setTitle("HAMROH sayt manzili").setView(e)
            .setPositiveButton("Saqlash") { _, _ -> Cfg.server = e.text.toString(); restartService() }
            .setNegativeButton("Bekor", null).show()
    }

    private fun restartService() {
        startService(Intent(this, HamrohService::class.java).putExtra("qayta", true))
        refresh()
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        startService(Intent(this, HamrohService::class.java).putExtra("ovoz", true))
        refresh()
    }
}

/** Ko'rinmas oyna: xizmatni old planda ishga tushiradi va darhol yopiladi. */
class StarterActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        HamrohService.start(this)
        finish()
        overridePendingTransition(0, 0)
    }
}

/** Telefon yoqilganda yoki ilova yangilanganda — HAMROH o'zi ishga tushadi. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        Cfg.init(context)
        HamrohService.start(context)
    }
}
