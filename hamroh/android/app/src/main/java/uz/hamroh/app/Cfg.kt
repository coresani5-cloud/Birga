package uz.hamroh.app

import android.content.Context
import android.content.SharedPreferences
import android.os.Build
import android.os.Handler
import android.os.Looper

/** Ilova sozlamalari (server manzili, qurilma kaliti, ulash kodi, ovoz). */
object Cfg {
    const val DEFAULT_SERVER = "https://hamroh-i5j5.onrender.com"
    private var p: SharedPreferences? = null

    fun init(ctx: Context) {
        if (p == null) p = ctx.applicationContext.getSharedPreferences("hamroh", Context.MODE_PRIVATE)
    }

    private fun s(k: String, d: String = "") = p?.getString(k, d) ?: d
    private fun put(k: String, v: String) { p?.edit()?.putString(k, v)?.apply() }

    var server: String
        get() = s("server", DEFAULT_SERVER)
        set(v) = put("server", v.trim().trimEnd('/'))
    var secret: String
        get() = s("secret")
        set(v) = put("secret", v)
    var name: String
        get() = s("name", defaultName())
        set(v) = put("name", v)
    var pairCode: String
        get() = s("pair_code")
        set(v) = put("pair_code", v)
    var voice: Boolean
        get() = p?.getBoolean("voice", true) ?: true
        set(v) { p?.edit()?.putBoolean("voice", v)?.apply() }

    private fun defaultName(): String {
        val m = Build.MANUFACTURER.orEmpty().lowercase()
        val brand = if (m.isEmpty()) "Android" else m.replaceFirstChar { it.uppercase() }
        return "$brand telefon"
    }

    /** https://… -> wss://… */
    fun wsBase(): String {
        var u = server.trim().trimEnd('/')
        if (u.startsWith("http")) u = "ws" + u.substring(4)
        for (t in listOf("/ws/pc", "/ws/pair")) if (u.endsWith(t)) u = u.dropLast(t.length)
        return u
    }
}

/** Xizmat holatini ilova oynasiga yetkazish. */
object Bus {
    @Volatile var status: String = "Ishga tushmoqda…"
    @Volatile var code: String = ""
    @Volatile var online: Boolean = false
    @Volatile var voiceNote: String = ""
    var listener: Runnable? = null
    private val main = Handler(Looper.getMainLooper())

    fun set(status: String? = null, code: String? = null, online: Boolean? = null, voice: String? = null) {
        status?.let { this.status = it }
        code?.let { this.code = it }
        online?.let { this.online = it }
        voice?.let { this.voiceNote = it }
        main.post { listener?.run() }
    }
}
