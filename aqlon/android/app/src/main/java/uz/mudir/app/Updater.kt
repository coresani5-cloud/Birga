package uz.mudir.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.os.Build
import android.util.Log
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/**
 * O'zini yangilash: har 5 daqiqada relizdagi `android-versiya.txt` tekshiriladi; yangi versiya chiqsa APK yuklab olinadi
 * va Android'ning o'rnatish oynasi chiqadi (Android ilovani egasining roziligisiz o'rnatishga ruxsat bermaydi —
 * bitta «Yangilash» tugmasi). Birinchi marta Android «Noma'lum ilovalarni o'rnatish» ruxsatini so'raydi.
 */
object Updater {
    private const val BASE = "https://github.com/coresani5-cloud/Birga/releases/download/mudir-latest"
    private const val TAG = "MUDIR-yangilash"
    private const val CH = "mudir_yangilash"
    @Volatile private var running = false

    fun start(ctx: Context) {
        if (running) return
        running = true
        val app = ctx.applicationContext
        thread(isDaemon = true, name = "mudir-yangilash") {
            Thread.sleep(60_000)
            while (true) {
                try { check(app) } catch (e: Exception) { Log.i(TAG, "tekshiruv: $e") }
                Thread.sleep(5 * 60_000L)
            }
        }
    }

    private fun num(v: String): List<Int> = v.trim().split(".").map { it.toIntOrNull() ?: 0 }

    private fun newer(a: String, b: String): Boolean {
        val x = num(a); val y = num(b)
        for (i in 0 until maxOf(x.size, y.size)) {
            val p = x.getOrElse(i) { 0 }; val q = y.getOrElse(i) { 0 }
            if (p != q) return p > q
        }
        return false
    }

    private fun open(url: String): HttpURLConnection {
        var u = URL(url)
        repeat(5) {                                   // GitHub -> objects.githubusercontent yo'naltirishi
            val c = u.openConnection() as HttpURLConnection
            c.instanceFollowRedirects = false
            c.connectTimeout = 20_000; c.readTimeout = 60_000
            c.setRequestProperty("User-Agent", "MUDIR")
            val code = c.responseCode
            if (code in 300..399) { u = URL(u, c.getHeaderField("Location")); c.disconnect() } else return c
        }
        throw IllegalStateException("Juda ko'p yo'naltirish")
    }

    /** Server ko'chirilsa: relizdagi `server-manzil.txt` — standart (…onrender.com) manzildagi ilova yangisiga o'zi o'tadi. */
    private fun checkServer(ctx: Context) {
        val new = open("$BASE/server-manzil.txt").inputStream.use { it.readBytes().decodeToString().trim().trimEnd('/') }
        Cfg.init(ctx)
        val cur = Cfg.server.trimEnd('/')
        if (new.startsWith("https://") && !new.contains(' ') && new != cur && cur.contains(".onrender.com")) {
            Cfg.server = new
            Log.i(TAG, "Server manzili yangilandi: $cur -> $new")
        }
    }

    fun check(ctx: Context) {
        try { checkServer(ctx) } catch (e: Exception) { Log.i(TAG, "server manzili: $e") }
        val cur = BuildConfigLite.version(ctx)
        val latest = open("$BASE/android-versiya.txt").inputStream.use { it.readBytes().decodeToString().trim() }
        if (latest.isEmpty() || !newer(latest, cur)) return
        val prefs = ctx.getSharedPreferences("mudir_yangilash", Context.MODE_PRIVATE)
        val last = prefs.getString("urinish", "")
        val lastAt = prefs.getLong("vaqt", 0)
        if (last == latest && System.currentTimeMillis() - lastAt < 6 * 3600_000L) return   // har 5 daqiqada bezovta qilmasin
        prefs.edit().putString("urinish", latest).putLong("vaqt", System.currentTimeMillis()).apply()
        Log.i(TAG, "Yangi versiya $latest (hozirgi $cur) — yuklanmoqda")
        install(ctx)
    }

    private fun install(ctx: Context) {
        val pi = ctx.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        if (Build.VERSION.SDK_INT >= 31) params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
        val id = pi.createSession(params)
        pi.openSession(id).use { s ->
            open("$BASE/MUDIR.apk").inputStream.use { inp ->
                s.openWrite("mudir.apk", 0, -1).use { out -> inp.copyTo(out); s.fsync(out) }
            }
            val flags = PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
            val p = PendingIntent.getBroadcast(ctx, 7, Intent(ctx, UpdateReceiver::class.java), flags)
            s.commit(p.intentSender)
        }
    }

    fun notifyConfirm(ctx: Context, confirm: Intent) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CH) == null)
            nm.createNotificationChannel(NotificationChannel(CH, "MUDIR yangilanishi", NotificationManager.IMPORTANCE_HIGH))
        confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= 23) PendingIntent.FLAG_IMMUTABLE else 0)
        val pi = PendingIntent.getActivity(ctx, 8, confirm, flags)
        val b = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(ctx, CH) else Notification.Builder(ctx)
        nm.notify(4242, b.setContentTitle("MUDIR yangilanishi tayyor").setContentText("Bosing — «Yangilash» ni tasdiqlang")
            .setSmallIcon(android.R.drawable.stat_sys_download_done).setContentIntent(pi).setAutoCancel(true).build())
        try { ctx.startActivity(confirm) } catch (_: Exception) {}   // ilova ochiq bo'lsa darhol chiqadi
    }
}

class UpdateReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        when (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, -99)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION")
                val confirm = if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)
                    else intent.getParcelableExtra(Intent.EXTRA_INTENT)
                if (confirm != null) Updater.notifyConfirm(ctx, confirm)
            }
            PackageInstaller.STATUS_SUCCESS -> Log.i("MUDIR-yangilash", "Yangilandi")
            else -> Log.w("MUDIR-yangilash", "O'rnatilmadi: ${intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)}")
        }
    }
}
