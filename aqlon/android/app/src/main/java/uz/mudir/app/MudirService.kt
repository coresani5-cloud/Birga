package uz.mudir.app

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.util.Log
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONArray
import org.json.JSONObject
import java.net.URLEncoder
import java.security.SecureRandom
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/**
 * Doimiy ishlaydigan xizmat: MUDIR serveriga WebSocket orqali ulanadi, buyruqlarni bajaradi va natijani qaytaradi.
 * Birinchi marta — 6 belgili ichki kod ko'rsatadi (/ws/pair); egasi kodni ilovaga kiritgach doimiy kalit keladi.
 */
class MudirService : Service() {
    companion object {
        const val TAG = "MUDIR"
        @Volatile var instance: MudirService? = null

        fun start(ctx: Context) {
            val i = Intent(ctx, MudirService::class.java)
            try {
                if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i) else ctx.startService(i)
            } catch (e: Exception) {
                Log.w(TAG, "Xizmat ishga tushmadi: $e")
            }
        }
    }

    private val client = OkHttpClient.Builder()
        .pingInterval(25, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .connectTimeout(90, TimeUnit.SECONDS)
        .build()
    private val main = Handler(Looper.getMainLooper())
    private val exec = Executors.newCachedThreadPool()
    private var ws: WebSocket? = null
    // WebSocket ba'zi VPN/proksilarda to'siladi (server oddiy GET ko'radi -> 404). Shunda HTTPS long-poll'ga o'tamiz.
    private val http = OkHttpClient.Builder().connectTimeout(30, TimeUnit.SECONDS).readTimeout(50, TimeUnit.SECONDS).build()
    @Volatile private var httpMode = false
    @Volatile private var httpName = ""
    private var wsFails = 0
    private var gen = 0                       // har yangi ulanishda oshadi — eski ulanishlarning qayta urinishlari bekor bo'ladi
    private var wake: PowerManager.WakeLock? = null
    var voice: Voice? = null
        private set
    val tts: Speaker by lazy { Speaker(this) }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        instance = this
        Cfg.init(this)
        goForeground()
        try {
            val pm = getSystemService(PowerManager::class.java)
            wake = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "mudir:aloqa").apply { setReferenceCounted(false); acquire() }
        } catch (_: Exception) {}
        connect()
        startVoice()
        Updater.start(this)                   // har 5 daqiqada yangi versiyani tekshiradi
        startLan()
    }

    // ------------------------------------------------------------------ ofis tarmog'idan ulanish so'rovi
    // Ofis kompyuteri («Atrofdagi qurilmalar» → «Ulanish so'rovi») UDP 47800 ga "MUDIR?ulash" yuboradi.
    // Telefon ulanmagan bo'lsa — ekranda ulash kodi bilan bildirishnoma chiqadi; rahbar shu kodni MUDIR ga teradi.
    // Kod tarmoq orqali qaytarilmaydi (faqat telefon ekranida) — begona odam ulay olmaydi.
    @Volatile private var lanOn = false
    private var mlock: android.net.wifi.WifiManager.MulticastLock? = null

    private fun startLan() {
        if (lanOn) return
        lanOn = true
        try {
            val wm = applicationContext.getSystemService(Context.WIFI_SERVICE) as android.net.wifi.WifiManager
            mlock = wm.createMulticastLock("mudir:lan").apply { setReferenceCounted(false); acquire() }
        } catch (_: Exception) {}
        Thread {
            var sock: java.net.DatagramSocket? = null
            while (lanOn) {
                try {
                    val sk = sock ?: java.net.DatagramSocket(null).apply {
                        reuseAddress = true; broadcast = true; bind(java.net.InetSocketAddress(47800))
                    }.also { sock = it }
                    val buf = ByteArray(512)
                    val p = java.net.DatagramPacket(buf, buf.size)
                    sk.receive(p)
                    val msg = String(p.data, 0, p.length)
                    if (!msg.startsWith("MUDIR?ulash")) continue
                    val holat = if (Cfg.secret.isEmpty()) "kutmoqda" else "ulangan"
                    val ans = "MUDIR!$holat|${Cfg.name}|${Build.MANUFACTURER} ${Build.MODEL}".toByteArray()
                    sk.send(java.net.DatagramPacket(ans, ans.size, p.address, p.port))
                    if (Cfg.secret.isEmpty()) main.post { showPairRequest() }
                } catch (e: Exception) {
                    Log.w(TAG, "LAN: $e")
                    try { sock?.close() } catch (_: Exception) {}
                    sock = null
                    try { Thread.sleep(5000) } catch (_: Exception) {}
                }
            }
            try { sock?.close() } catch (_: Exception) {}
        }.apply { isDaemon = true; name = "mudir-lan" }.start()
    }

    private fun showPairRequest() {
        if (Cfg.pairCode.isEmpty()) { Cfg.pairCode = newCode(); reconnect() }
        val shown = Cfg.pairCode.take(3) + "-" + Cfg.pairCode.drop(3)
        Bus.set(status = "MUDIR ulanish so'rovi keldi — kodni rahbarga ayting", code = shown)
        try {
            val nm = getSystemService(NotificationManager::class.java)
            if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel("mudir_sorov") == null)
                nm.createNotificationChannel(NotificationChannel("mudir_sorov", "MUDIR ulanish so'rovi", NotificationManager.IMPORTANCE_HIGH))
            val open = PendingIntent.getActivity(this, 2, Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            val b = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, "mudir_sorov") else Notification.Builder(this)
            nm.notify(7, b.setContentTitle("MUDIR ulanish so'rovi").setContentText("Ulash kodi: $shown — rahbar MUDIR ga shu kodni teradi")
                .setStyle(Notification.BigTextStyle().bigText("Ulash kodi: $shown\nRahbar MUDIR ilovasida shu kodni teradi va telefon ulanadi."))
                .setSmallIcon(android.R.drawable.ic_dialog_info).setContentIntent(open).setAutoCancel(true).build())
        } catch (_: Exception) {}
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        goForeground()                        // ruxsatlar o'zgargan bo'lishi mumkin (mikrofon, joylashuv)
        if (intent?.getBooleanExtra("qayta", false) == true) reconnect()
        if (intent?.getBooleanExtra("ovoz", false) == true) startVoice()
        return START_STICKY
    }

    override fun onDestroy() {
        instance = null
        gen++
        ws?.close(1000, "bye")
        voice?.stop()
        lanOn = false
        try { mlock?.release() } catch (_: Exception) {}
        try { wake?.release() } catch (_: Exception) {}
        super.onDestroy()
        if (Cfg.secret.isNotEmpty()) main.postDelayed({ start(applicationContext) }, 3000)
    }

    override fun onTaskRemoved(rootIntent: Intent?) {
        start(applicationContext)             // ilova ro'yxatdan surib yopilsa ham ishlashda davom etadi
        super.onTaskRemoved(rootIntent)
    }

    // ------------------------------------------------------------------ bildirishnoma (old plan xizmati)
    private fun has(p: String) = checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED

    private fun notification(text: String): Notification {
        val nm = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel("mudir") == null) {
            nm.createNotificationChannel(NotificationChannel("mudir", "MUDIR aloqasi", NotificationManager.IMPORTANCE_LOW))
        }
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val b = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, "mudir") else Notification.Builder(this)
        return b.setContentTitle("MUDIR").setContentText(text).setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentIntent(open).setOngoing(true).build()
    }

    private fun goForeground(text: String = Bus.status) {
        val n = notification(text)
        if (Build.VERSION.SDK_INT < 29) { startForeground(1, n); return }
        var type = 0
        if (Build.VERSION.SDK_INT >= 34) type = type or ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
        if (Cfg.voice && has(Manifest.permission.RECORD_AUDIO) && Build.VERSION.SDK_INT >= 30)
            type = type or ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
        if (has(Manifest.permission.ACCESS_FINE_LOCATION) || has(Manifest.permission.ACCESS_COARSE_LOCATION))
            type = type or ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION
        if (has(Manifest.permission.CAMERA) && Build.VERSION.SDK_INT >= 30)
            type = type or ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA
        try {
            startForeground(1, n, type)
            micFg = Build.VERSION.SDK_INT < 30 || (type and ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE) != 0
        } catch (e: Exception) {
            micFg = false
            // Orqa fondan (masalan, telefon yoqilganda) mikrofon/kamera turlari ruxsat etilmaydi — oddiy rejimda davom etamiz.
            Log.w(TAG, "Old plan turi rad etildi: $e")
            try {
                if (Build.VERSION.SDK_INT >= 34) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
                else startForeground(1, n)
            } catch (e2: Exception) { Log.w(TAG, "startForeground: $e2") }
        }
    }

    fun updateNotification(text: String) {
        try { getSystemService(NotificationManager::class.java).notify(1, notification(text)) } catch (_: Exception) {}
    }

    // ------------------------------------------------------------------ ovoz ("MUDIR, ...")
    /** Mikrofon turi bilan old planda ishlayaptimi (Android 11+: aks holda fon rejimida mikrofon jim yozadi). */
    @Volatile var micFg = Build.VERSION.SDK_INT < 30

    fun startVoice() {
        main.post {
            voice?.stop()
            voice = null
            if (Cfg.voice && has(Manifest.permission.RECORD_AUDIO)) {
                if (!micFg) goForeground()
                voice = Voice(this).also { it.start() }
                if (!micFg) {
                    val t = "Mikrofon fon rejimida yopiq — MUDIR ilovasini bir marta oching (telefon qayta yoqilgandan keyin ham)"
                    Bus.set(voice = t); sendVoiceState(t)
                }
            }
            else {
                Bus.set(voice = if (Cfg.voice) "Ovoz uchun mikrofon ruxsatini bering" else "Ovozli chaqiruv o'chiq")
                sendVoiceState(if (Cfg.voice) "Mikrofon ruxsati berilmagan" else "Ovozli chaqiruv o'chiq (ilovada yoqing)")
            }
        }
    }

    /** Ovoz holati serverga — MUDIR saytida Sozlamalar → Qurilmalar bo'limida ko'rinadi. */
    fun sendVoiceState(text: String, heard: String? = null) {
        val m = JSONObject().put("type", "ovoz_holat").put("text", text)
        if (heard != null) m.put("eshitildi", heard.take(120))
        try { out(m.toString()) } catch (_: Exception) {}
    }

    fun sendVoice(text: String) {
        val m = JSONObject().put("type", "voice").put("id", UUID.randomUUID().toString().take(8)).put("text", text).put("audio", true)
        if (!out(m.toString())) voice?.speakLocal("Server bilan aloqa yo'q")
    }

    // ------------------------------------------------------------------ server bilan aloqa
    fun reconnect() {
        main.post { gen++; ws?.cancel(); ws = null; connect() }
    }

    private fun retry(g: Int, ms: Long) {
        main.postDelayed({ if (g == gen) connect() }, ms)
    }

    private fun enc(s: String) = URLEncoder.encode(s, "UTF-8")

    private fun connect() {
        val g = ++gen
        if (Cfg.secret.isEmpty()) { if (httpMode) pairHttp(g) else pair(g) }
        else { if (httpMode) agentHttp(g) else agent(g) }
    }

    /** Serverga xabar: WebSocket yoki (to'silgan bo'lsa) HTTPS. */
    private fun out(text: String): Boolean {
        if (httpMode) { postSend(text); return httpName.isNotEmpty() }
        return ws?.send(text) == true
    }

    /** WebSocket ishlamasa (VPN/proksi Upgrade sarlavhasini olib tashlaydi) — HTTPS ga o'tish kerakmi. */
    private fun wsBlocked(response: Response?): Boolean {
        val c = response?.code ?: 0
        if (c == 400 || c == 404 || c == 405 || c == 426) return true
        return ++wsFails >= 3
    }

    private fun post(path: String, body: JSONObject): Pair<Int, JSONObject?> {
        val req = Request.Builder().url(Cfg.server.trimEnd('/') + path)
            .post(body.toString().toRequestBody("application/json".toMediaType())).build()
        http.newCall(req).execute().use { r ->
            val t = r.body?.string().orEmpty()
            return r.code to (try { JSONObject(t) } catch (_: Exception) { null })
        }
    }

    private fun postSend(text: String) {
        val name = httpName
        if (name.isEmpty()) return
        exec.execute {
            try {
                post("/api/dev/send", JSONObject().put("name", name).put("secret", Cfg.secret).put("msgs", JSONArray().put(JSONObject(text))))
            } catch (e: Exception) { Log.w(TAG, "HTTPS yuborish: $e") }
        }
    }

    private fun helloInfo(): JSONObject = JSONObject()
        .put("turi", "telefon").put("os", "Android ${Build.VERSION.RELEASE}").put("model", "${Build.MANUFACTURER} ${Build.MODEL}")
        .put("ilova", "MUDIR ${BuildConfigLite.version(this@MudirService)}")
        .put("termux_api", true).put("boshqaruv", MudirAccess.instance != null).put("ovoz", voice != null).put("ovoz_holat", Bus.voiceNote)

    private fun handleMsg(m: JSONObject, send: (String) -> Unit) {
        when (m.optString("type")) {
            "call" -> exec.execute { runCall(send, m) }
            "say" -> main.post { voice?.onSay(m) ?: tts.say(m.optString("speech", m.optString("text"))) }
        }
    }

    /** Ulash (HTTPS): kod ekranda; server long-poll bilan kalitni beradi. */
    private fun pairHttp(g: Int) {
        if (Cfg.pairCode.isEmpty()) Cfg.pairCode = newCode()
        val code = Cfg.pairCode
        val shown = code.take(3) + "-" + code.drop(3)
        Bus.set(status = "Ichki kodni MUDIR ilovasiga kiriting: Sozlamalar → Qurilmalar", code = shown, online = false)
        updateNotification("Ulash kodi: $shown")
        exec.execute {
            while (g == gen && Cfg.secret.isEmpty()) {
                try {
                    val (c, j) = post("/api/pair/poll", JSONObject().put("code", code).put("turi", "telefon").put("name", Cfg.name))
                    if (c == 200 && j?.optString("type") == "paired") {
                        Cfg.secret = j.optString("secret")
                        Cfg.name = j.optString("name", Cfg.name)
                        Cfg.pairCode = ""
                        Bus.set(status = "Ulandi: ${Cfg.name}", code = "")
                        try { getSystemService(NotificationManager::class.java).cancel(7) } catch (_: Exception) {}
                        main.post { if (g == gen) connect() }
                        return@execute
                    }
                    if (c != 200) Thread.sleep(5000)
                } catch (e: Exception) {
                    Bus.set(status = "Serverga ulanib bo'lmadi (${e.message}). Qayta urinilmoqda…")
                    try { Thread.sleep(10_000) } catch (_: Exception) {}
                }
            }
        }
    }

    /** Agent (HTTPS long-poll): salom -> buyruqlarni kutish -> javob yuborish. */
    private fun agentHttp(g: Int) {
        Bus.set(status = "Serverga ulanmoqda (HTTPS)…", code = "", online = false)
        exec.execute {
            var hello = false
            while (g == gen && Cfg.secret.isNotEmpty()) {
                try {
                    if (!hello) {
                        val (c, j) = post("/api/dev/hello", JSONObject().put("name", Cfg.name).put("secret", Cfg.secret).put("info", helloInfo()))
                        if (c == 401) {
                            Cfg.secret = ""
                            Bus.set(status = "Server bu qurilma kalitini qabul qilmadi — qayta ulash kerak")
                            main.post { if (g == gen) connect() }
                            return@execute
                        }
                        if (c != 200) { Thread.sleep(10_000); continue }
                        httpName = j?.optString("name").orEmpty().ifEmpty { Cfg.name }
                        hello = true
                        Bus.set(status = "✅ Ulangan: ${Cfg.name}", online = true)
                        updateNotification("Ulangan — buyruqlarni kutyapman")
                    }
                    val (c, j) = post("/api/dev/poll", JSONObject().put("name", httpName).put("secret", Cfg.secret))
                    when (c) {
                        200 -> {
                            val arr = j?.optJSONArray("msgs") ?: JSONArray()
                            for (i in 0 until arr.length()) arr.optJSONObject(i)?.let { m -> handleMsg(m) { postSend(it) } }
                        }
                        409 -> hello = false                      // server qayta ishga tushgan — qayta salom
                        401 -> hello = false
                        else -> { Bus.set(online = false); hello = false; Thread.sleep(5000) }
                    }
                } catch (e: Exception) {
                    Bus.set(online = false, status = "Aloqa uzildi (${e.message}). Qayta ulanmoqda…")
                    hello = false
                    try { Thread.sleep(8000) } catch (_: Exception) {}
                }
            }
        }
    }

    private fun newCode(): String {
        val abc = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        val r = SecureRandom()
        return (1..6).map { abc[r.nextInt(abc.length)] }.joinToString("")
    }

    private fun pair(g: Int) {
        if (Cfg.pairCode.isEmpty()) Cfg.pairCode = newCode()
        val code = Cfg.pairCode
        val shown = code.take(3) + "-" + code.drop(3)
        Bus.set(status = "Serverga ulanmoqda… (server uxlab yotgan bo'lsa 1 daqiqagacha)", code = "", online = false)
        val url = "${Cfg.wsBase()}/ws/pair?code=$code&turi=telefon&name=${enc(Cfg.name)}"
        ws = client.newWebSocket(Request.Builder().url(url).build(), object : WebSocketListener() {
            var paired = false
            override fun onOpen(webSocket: WebSocket, response: Response) {
                Bus.set(status = "Ichki kodni MUDIR ilovasiga kiriting: Sozlamalar → Qurilmalar", code = shown)
                updateNotification("Ulash kodi: $shown")
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                val m = try { JSONObject(text) } catch (_: Exception) { return }
                if (m.optString("type") == "paired") {
                    paired = true
                    Cfg.secret = m.optString("secret")
                    Cfg.name = m.optString("name", Cfg.name)
                    Cfg.pairCode = ""
                    Bus.set(status = "Ulandi: ${Cfg.name}", code = "")
                    try { getSystemService(NotificationManager::class.java).cancel(7) } catch (_: Exception) {}
                    webSocket.close(1000, "ok")
                    retry(g, 500)
                }
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                if (g != gen) return
                if (wsBlocked(response)) {
                    httpMode = true
                    Log.w(TAG, "WebSocket to'silgan (${response?.code}) — HTTPS orqali ulanamiz")
                    retry(g, 500)
                    return
                }
                Bus.set(status = "Serverga ulanib bo'lmadi (${t.message ?: t}). 10 soniyadan keyin yana…")
                retry(g, 10_000)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                if (!paired && g == gen) retry(g, 5_000)
            }
        })
    }

    private fun agent(g: Int) {
        Bus.set(status = "Serverga ulanmoqda…", code = "", online = false)
        val url = "${Cfg.wsBase()}/ws/pc?name=${enc(Cfg.name)}&secret=${enc(Cfg.secret)}"
        ws = client.newWebSocket(Request.Builder().url(url).build(), object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                wsFails = 0
                webSocket.send(JSONObject().put("type", "hello").put("info", helloInfo()).toString())
                Bus.set(status = "✅ Ulangan: ${Cfg.name}", online = true)
                updateNotification("Ulangan — buyruqlarni kutyapman")
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                val m = try { JSONObject(text) } catch (_: Exception) { return }
                handleMsg(m) { webSocket.send(it) }
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                if (g != gen) return
                Bus.set(online = false)
                val c = response?.code ?: 0
                if (c == 401 || c == 403) {
                    Cfg.secret = ""                        // kalit bekor qilingan — yangi ulash kodi chiqadi
                    Bus.set(status = "Server bu qurilma kalitini qabul qilmadi — qayta ulash kerak")
                    retry(g, 1_000)
                } else if (wsBlocked(response)) {
                    httpMode = true
                    Log.w(TAG, "WebSocket to'silgan ($c) — HTTPS orqali ulanamiz")
                    retry(g, 500)
                } else {
                    Bus.set(status = "Aloqa uzildi (${t.message ?: t}). Qayta ulanmoqda…")
                    updateNotification("Qayta ulanmoqda…")
                    retry(g, 10_000)
                }
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                if (g != gen) return
                Bus.set(online = false, status = "Aloqa yopildi. Qayta ulanmoqda…")
                retry(g, 5_000)
            }
        })
    }

    private fun runCall(send: (String) -> Unit, m: JSONObject) {
        val id = m.optString("id")
        val action = m.optString("action")
        val params = m.optJSONObject("params") ?: JSONObject()
        val res = JSONObject().put("type", "result").put("id", id)
        try {
            res.put("ok", true).put("data", Actions.handle(this, action, params) ?: JSONObject.NULL)
        } catch (e: Throwable) {
            res.put("ok", false).put("error", e.message ?: e.toString())
        }
        send(res.toString())
    }
}

object BuildConfigLite {
    fun version(ctx: Context): String = try {
        ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: "?"
    } catch (_: Exception) { "?" }
}
