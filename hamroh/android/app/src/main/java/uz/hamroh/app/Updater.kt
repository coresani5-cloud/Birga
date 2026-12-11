package uz.hamroh.app

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.os.Build
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/** O'z-o'zini yangilash: serverdagi versiyani tekshiradi, yangi APK ni yuklab, PackageInstaller bilan o'rnatadi.
 *  Tasdiq oynasi chiqsa — «Maxsus imkoniyatlar» orqali «Yangilash» tugmasini o'zi bosadi. */
object Updater {
    @Volatile private var busy = false
    @Volatile var autoClickUntil = 0L
    @Volatile var note: String = ""

    fun current(ctx: Context): Long {
        val pi = ctx.packageManager.getPackageInfo(ctx.packageName, 0)
        @Suppress("DEPRECATION")
        return if (Build.VERSION.SDK_INT >= 28) pi.longVersionCode else pi.versionCode.toLong()
    }

    private fun open(url: String): HttpURLConnection {
        var u = url
        repeat(6) {
            val c = URL(u).openConnection() as HttpURLConnection
            c.instanceFollowRedirects = false
            c.connectTimeout = 15000; c.readTimeout = 60000
            c.setRequestProperty("User-Agent", "HAMROH-android")
            val code = c.responseCode
            if (code in 300..399) { u = URL(URL(u), c.getHeaderField("Location")).toString(); c.disconnect() }
            else if (code == 200) return c
            else throw IllegalStateException("HTTP $code")
        }
        throw IllegalStateException("Yo'naltirish ko'p")
    }

    fun latest(): Long? = try {
        open(Cfg.server.trimEnd('/') + "/o/hamroh-versiya?t=" + System.currentTimeMillis())
            .inputStream.bufferedReader().use { it.readText().trim().toLongOrNull() }
    } catch (_: Exception) { null }

    /** Yangi versiya bo'lsa — yuklab o'rnatadi. Fon oqimida chaqiring. */
    fun check(ctx: Context): JSONObject {
        val cur = current(ctx)
        val lat = latest() ?: return JSONObject().put("ok", false).put("xato", "Server versiyasini bilib bo'lmadi").put("hozirgi", cur)
        if (lat <= cur) return JSONObject().put("yangi_versiya", false).put("hozirgi", cur)
        if (busy) return JSONObject().put("jarayonda", true)
        busy = true
        try {
            note = "Yangi versiya ($lat) yuklanmoqda…"; Bus.set()
            val f = File(ctx.cacheDir, "hamroh-yangi.apk")
            open(Cfg.server.trimEnd('/') + "/o/hamroh.apk").inputStream.use { inp -> f.outputStream().use { inp.copyTo(it) } }
            if (f.length() < 100_000) throw IllegalStateException("APK to'liq yuklanmadi")
            install(ctx, f)
            note = "Yangi versiya ($lat) o'rnatilmoqda…"; Bus.set()
            return JSONObject().put("yangilanmoqda", true).put("hozirgi", cur).put("yangi", lat)
        } catch (e: Exception) {
            note = "Yangilanmadi: ${e.message}"; Bus.set()
            return JSONObject().put("ok", false).put("xato", e.message ?: e.toString())
        } finally { busy = false }
    }

    private fun install(ctx: Context, f: File) {
        val pi = ctx.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        params.setAppPackageName(ctx.packageName)
        if (Build.VERSION.SDK_INT >= 31) params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
        val id = pi.createSession(params)
        pi.openSession(id).use { s ->
            s.openWrite("hamroh.apk", 0, f.length()).use { out ->
                f.inputStream().use { it.copyTo(out) }
                s.fsync(out)
            }
            val flags = PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
            val pend = PendingIntent.getBroadcast(ctx, 77, Intent(ctx, UpdateReceiver::class.java), flags)
            s.commit(pend.intentSender)
        }
    }

    /** O'rnatish oynasidagi «Yangilash/O'rnatish» tugmasini bosib qo'yadi (faqat tizim o'rnatuvchisida, 90 soniya ichida). */
    fun autoClick() {
        Thread {
            while (System.currentTimeMillis() < autoClickUntil) {
                try {
                    val a = HamrohAccess.instance
                    if (a != null && a.foreground().contains("installer")) {
                        if (a.clickExact("Update", "Install", "Yangilash", "O'rnatish", "Обновить", "Установить")) {
                            autoClickUntil = 0; break
                        }
                    }
                } catch (_: Exception) {}
                Thread.sleep(700)
            }
        }.start()
    }
}

class UpdateReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        when (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, -999)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION")
                val confirm = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT) ?: return
                confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                Updater.autoClickUntil = System.currentTimeMillis() + 90_000
                try { ctx.startActivity(confirm) } catch (_: Exception) {}
                Updater.autoClick()
            }
            PackageInstaller.STATUS_SUCCESS -> { Updater.note = "Yangilandi ✅"; Bus.set() }
            else -> {
                Updater.note = "Yangilanmadi: " + (intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: "bekor qilindi")
                Bus.set()
            }
        }
    }
}
