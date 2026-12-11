package uz.hamroh.app

import android.content.ContentValues
import android.content.Context
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.os.ParcelFileDescriptor
import android.provider.MediaStore
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Galereyaga saqlash: Pictures/HAMROH (rasm) va Movies/HAMROH (video). */
object Gallery {
    fun name(prefix: String, ext: String) =
        "HAMROH_${prefix}_" + SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date()) + "." + ext

    /** Yoziladigan joy: (fd, tugatish funksiyasi -> galereyadagi manzil). */
    class Target(val pfd: ParcelFileDescriptor, val done: () -> String, val fail: () -> Unit)

    fun open(ctx: Context, video: Boolean, fileName: String): Target {
        val mime = if (video) "video/mp4" else "image/jpeg"
        if (Build.VERSION.SDK_INT >= 29) {
            val coll = if (video) MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
                       else MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            val cv = ContentValues().apply {
                put(MediaStore.MediaColumns.DISPLAY_NAME, fileName)
                put(MediaStore.MediaColumns.MIME_TYPE, mime)
                put(MediaStore.MediaColumns.RELATIVE_PATH, (if (video) Environment.DIRECTORY_MOVIES else Environment.DIRECTORY_PICTURES) + "/HAMROH")
                put(MediaStore.MediaColumns.IS_PENDING, 1)
            }
            val uri: Uri = ctx.contentResolver.insert(coll, cv) ?: throw IllegalStateException("Galereyaga yozib bo'lmadi")
            val pfd = ctx.contentResolver.openFileDescriptor(uri, "w") ?: throw IllegalStateException("Galereya fayli ochilmadi")
            return Target(pfd, {
                try { pfd.close() } catch (_: Exception) {}
                ctx.contentResolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
                (if (video) "Movies" else "Pictures") + "/HAMROH/" + fileName
            }, {
                try { pfd.close() } catch (_: Exception) {}
                try { ctx.contentResolver.delete(uri, null, null) } catch (_: Exception) {}
            })
        }
        @Suppress("DEPRECATION")
        val dir = File(Environment.getExternalStoragePublicDirectory(
            if (video) Environment.DIRECTORY_MOVIES else Environment.DIRECTORY_PICTURES), "HAMROH").apply { mkdirs() }
        val f = File(dir, fileName)
        val pfd = ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_CREATE or ParcelFileDescriptor.MODE_READ_WRITE or ParcelFileDescriptor.MODE_TRUNCATE)
        return Target(pfd, {
            try { pfd.close() } catch (_: Exception) {}
            MediaScannerConnection.scanFile(ctx, arrayOf(f.absolutePath), arrayOf(mime), null)
            f.absolutePath
        }, {
            try { pfd.close() } catch (_: Exception) {}
            f.delete()
        })
    }

    fun saveImage(ctx: Context, bytes: ByteArray, prefix: String): String {
        val t = open(ctx, false, name(prefix, "jpg"))
        try {
            ParcelFileDescriptor.AutoCloseOutputStream(ParcelFileDescriptor.dup(t.pfd.fileDescriptor)).use { it.write(bytes) }
        } catch (e: Exception) { t.fail(); throw e }
        return t.done()
    }
}
