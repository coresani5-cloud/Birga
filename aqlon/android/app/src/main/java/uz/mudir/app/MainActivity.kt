package uz.mudir.app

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
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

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
            this.text = "«MUDIR, …» deb ovoz bilan chaqirish"; setTextColor(this@MainActivity.text); isChecked = Cfg.voice
            setOnCheckedChangeListener { _, on -> Cfg.voice = on; startService(Intent(this@MainActivity, MudirService::class.java).putExtra("ovoz", true)) }
        }

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(22), dp(18), dp(28))
            setBackgroundColor(bg)
            addView(tv("MUDIR", 30f, accent, true))
            addView(tv("Kompaniya AI boshqaruvchisi — telefonni siz uchun boshqaradi", 14f, dim))
            addView(box(tv("Holat", 13f, dim), status, code,
                tv("Kod chiqsa — MUDIR ilovasida: Sozlamalar → Qurilmalar → «Qurilma ulash» ga yozing yoki «Ulash» tugmasini bosing.", 13f, dim)))
            addView(box(tv("Bir martalik sozlash", 16f, text, true),
                tv("Hammasini yoqsangiz MUDIR telefonda ilova ochadi, Telegram va 1C xabarlarini ochadi, eslatadi, rasm oladi.", 13f, dim),
                accessBtn, permBtn, batBtn, voiceBox, voiceNote))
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
        setContentView(ScrollView(this).apply { setBackgroundColor(bg); addView(root) })
        MudirService.start(this)
        Bus.listener = Runnable { refresh() }
        handleInvite(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleInvite(intent)
    }

    /** Taklif havolasi (QR): server bir martalik token evaziga qurilma kalitini beradi — kod kiritish shart emas. */
    private fun handleInvite(i: Intent?) {
        val u = i?.data ?: return
        if (u.scheme != "mudir" || u.host != "ulash") return
        val t = u.getQueryParameter("t").orEmpty()
        val srv = u.getQueryParameter("s").orEmpty().trimEnd('/')
        if (t.isEmpty()) return
        Bus.set("Ulanmoqda…")
        Thread {
            val res = try {
                val base = if (srv.startsWith("https://")) srv else Cfg.server
                val c = (java.net.URL("$base/api/devices/claim").openConnection() as java.net.HttpURLConnection).apply {
                    requestMethod = "POST"; doOutput = true; connectTimeout = 20000; readTimeout = 70000
                    setRequestProperty("Content-Type", "application/json")
                }
                val body = org.json.JSONObject().put("t", t).put("name", Cfg.name).toString()
                c.outputStream.use { it.write(body.toByteArray()) }
                val code = c.responseCode
                val txt = (if (code in 200..299) c.inputStream else c.errorStream)?.bufferedReader()?.readText().orEmpty()
                val j = try { org.json.JSONObject(txt) } catch (_: Exception) { org.json.JSONObject() }
                if (code in 200..299 && j.optString("secret").isNotEmpty()) {
                    Cfg.server = base
                    Cfg.secret = j.optString("secret")
                    if (j.optString("name").isNotEmpty()) Cfg.name = j.optString("name")
                    Cfg.pairCode = ""
                    "ok"
                } else j.optString("detail", j.optString("error", "Taklif yaroqsiz ($code)"))
            } catch (e: Exception) { "Server bilan aloqa yo'q: ${e.message}" }
            runOnUiThread {
                if (res == "ok") {
                    Toast.makeText(this, "✅ MUDIR ga ulandi", Toast.LENGTH_LONG).show()
                    restartService()
                } else {
                    Bus.set("Ulanmadi: $res")
                    Toast.makeText(this, "Ulanmadi: $res", Toast.LENGTH_LONG).show()
                }
                refresh()
            }
        }.start()
    }

    private var serverTv: TextView? = null

    override fun onResume() {
        super.onResume()
        Bus.listener = Runnable { refresh() }
        MudirService.start(this)            // old planda ishga tushirish: mikrofon/kamera turlari shu paytda ruxsat etiladi
        refresh()
    }

    override fun onDestroy() {
        if (Bus.listener != null) Bus.listener = null
        super.onDestroy()
    }

    private fun accessOn(): Boolean {
        if (MudirAccess.instance != null) return true
        val list = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: return false
        return list.contains(ComponentName(this, MudirAccess::class.java).flattenToString())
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
        mark(accessBtn, accessOn(), "1. Telefonni boshqarishni yoqish")
        mark(permBtn, permsOk(), "2. Ruxsatlarni berish")
        mark(batBtn, batteryOk(), "3. Uxlab qolmasligi uchun (batareya)")
    }

    private fun openAccessibility() {
        AlertDialog.Builder(this)
            .setTitle("Telefonni boshqarish")
            .setMessage("Ochilgan oynada: «O'rnatilgan ilovalar» (Installed apps) → MUDIR → Yoqish → Ruxsat berish.\n\n" +
                "Samsung va Android 13+: «Cheklangan sozlama» deb yoqilmasa — Sozlamalar → Ilovalar → MUDIR → yuqoridagi ⋮ → " +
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
        AlertDialog.Builder(this).setTitle("MUDIR sayt manzili").setView(e)
            .setPositiveButton("Saqlash") { _, _ -> Cfg.server = e.text.toString(); restartService() }
            .setNegativeButton("Bekor", null).show()
    }

    private fun restartService() {
        startService(Intent(this, MudirService::class.java).putExtra("qayta", true))
        refresh()
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        startService(Intent(this, MudirService::class.java).putExtra("ovoz", true))
        refresh()
    }
}

/** Ko'rinmas oyna: xizmatni old planda ishga tushiradi va darhol yopiladi. */
class StarterActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        MudirService.start(this)
        finish()
        overridePendingTransition(0, 0)
    }
}

/** Telefon yoqilganda yoki ilova yangilanganda — MUDIR o'zi ishga tushadi. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        Cfg.init(context)
        MudirService.start(context)
    }
}
