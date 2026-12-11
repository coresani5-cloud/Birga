package uz.hamroh.app

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.MediaPlayer
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.util.Base64
import org.json.JSONObject
import java.io.File
import java.util.Locale

/** Javobni ovoz bilan aytish: telefonning o'z ovozi (TextToSpeech). */
class Speaker(ctx: Context) : TextToSpeech.OnInitListener {
    private var ready = false
    private val pending = mutableListOf<String>()
    private val tts = TextToSpeech(ctx.applicationContext, this)
    var onDone: (() -> Unit)? = null

    override fun onInit(status: Int) {
        if (status != TextToSpeech.SUCCESS) return
        for (l in listOf(Locale("uz", "UZ"), Locale("ru", "RU"), Locale.getDefault())) {
            val r = tts.setLanguage(l)
            if (r != TextToSpeech.LANG_MISSING_DATA && r != TextToSpeech.LANG_NOT_SUPPORTED) break
        }
        tts.setOnUtteranceProgressListener(object : android.speech.tts.UtteranceProgressListener() {
            override fun onStart(id: String?) {}
            override fun onDone(id: String?) { Handler(Looper.getMainLooper()).post { onDone?.invoke() } }
            @Deprecated("eski API") override fun onError(id: String?) { Handler(Looper.getMainLooper()).post { onDone?.invoke() } }
        })
        ready = true
        pending.forEach { say(it) }
        pending.clear()
    }

    fun say(text: String) {
        if (text.isBlank()) { onDone?.invoke(); return }
        if (!ready) { pending.add(text); return }
        tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "hamroh")
    }
}

/**
 * "HAMROH, ..." — ilovani ochmasdan ovozli buyruq. Telefonning nutq tanish xizmati (Google) bilan uzluksiz tinglaydi,
 * gap boshida "HAMROH" bo'lsa — qolgan qismini serverga yuboradi, javobni ovoz bilan aytadi.
 */
class Voice(private val svc: HamrohService) : RecognitionListener {
    companion object {
        private val WAKE = setOf("hamroh", "hamro", "hamrox", "xamroh", "xamro", "xamrox", "amroh", "hamroq", "hamrah",
            "хамрох", "хамро", "хамроҳ", "ҳамроҳ", "гамрох", "hamrohjon", "амро")
        private val PREFIX = listOf("hamr", "xamr", "amro", "хамр", "ҳамр", "гамр", "амро")
        const val FOLLOW_MS = 10_000L

        private fun dist(a: String, b: String): Int {
            var prev = IntArray(b.length + 1) { it }
            for (i in 1..a.length) {
                val cur = IntArray(b.length + 1); cur[0] = i
                for (j in 1..b.length) cur[j] = minOf(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + if (a[i - 1] == b[j - 1]) 0 else 1)
                prev = cur
            }
            return prev[b.length]
        }

        /** "HAMROH" turli yozilishi: ro'yxat, boshlanishi va 1–2 harf farqi (hamrof, xamrah, hamrohim, хамрох ...). */
        fun isWake(w: String): Boolean {
            if (w in WAKE || (w.length in 4..9 && PREFIX.any { w.startsWith(it) })) return true
            val t = w.map { c -> when (c) { 'х', 'x' -> 'h'; 'ҳ', 'г' -> 'h'; 'а' -> 'a'; 'м' -> 'm'; 'р' -> 'r'; 'о', 'ў' -> 'o'; else -> c } }
                .joinToString("")
            if (t.length !in 4..8 || t[0] !in "ha" || 'm' !in t.take(3) || 'r' !in t) return false
            return minOf(dist(t, "hamroh"), dist(t, "hamro")) <= (if (t.length <= 5) 1 else 2)
        }

        /** Gapda uyg'otuvchi so'z bo'lsa — undan keyingi buyruq ("" — faqat "HAMROH"), bo'lmasa null. */
        fun splitWake(text: String): String? {
            val words = Regex("[\\p{L}\\p{N}'ʻ’-]+").findAll(text.lowercase()).map { it.value }.toList()
            for ((i, w) in words.take(4).withIndex()) {
                if (isWake(w.trim('\'', 'ʻ', '’', '-'))) return words.drop(i + 1).joinToString(" ").trim()
                if (i + 1 < words.size && w.length <= 4 && isWake((w + words[i + 1]).trim('\'', 'ʻ', '’', '-')))
                    return words.drop(i + 2).joinToString(" ").trim()      // "ham roh", "xam ro"
            }
            return null
        }
    }

    private val main = Handler(Looper.getMainLooper())
    private var sr: SpeechRecognizer? = null
    private var running = false
    private var speaking = false
    private var followUntil = 0L
    private var player: MediaPlayer? = null
    private var lang: String? = "uz-UZ"
    private var errors = 0
    private var handled = false                       // shu tinglash siklida buyruq qayta ishlandi (partial/final takrorlanmasin)
    private val audio by lazy { svc.getSystemService(Context.AUDIO_SERVICE) as AudioManager }
    private var sysMuted = false

    /** Nutq tanish «bip» tovushini o'chirish: tizim/bildirishnoma oqimlarini jimlatamiz.
     *  Media (video, ovozli xabar) oqimiga TEGMAYMIZ — faqat hech narsa ijro etilmayotganda media bipini ham jimlatamiz. */
    private fun muteSys(on: Boolean) {
        val streams = mutableListOf(AudioManager.STREAM_SYSTEM, AudioManager.STREAM_NOTIFICATION)
        if (on && !audio.isMusicActive) streams.add(AudioManager.STREAM_MUSIC)
        for (st in streams) try {
            audio.adjustStreamVolume(st, if (on) AudioManager.ADJUST_MUTE else AudioManager.ADJUST_UNMUTE, 0)
        } catch (_: Exception) {}
        sysMuted = on
    }

    private fun state(text: String, heard: String? = null) {
        Bus.set(voice = text)
        svc.sendVoiceState(text, heard)
    }

    /** Samsung va boshqalarda standart nutq tanish — o'zlariniki (o'zbekchani bilmaydi). Google'niki bo'lsa — o'shani. */
    private fun recognizer(): SpeechRecognizer {
        val google = ComponentName("com.google.android.googlequicksearchbox",
            "com.google.android.voicesearch.serviceapi.GoogleRecognitionService")
        return try {
            svc.packageManager.getServiceInfo(google, 0)
            SpeechRecognizer.createSpeechRecognizer(svc, google)
        } catch (_: Exception) {
            SpeechRecognizer.createSpeechRecognizer(svc)
        }
    }

    fun start() {
        if (!SpeechRecognizer.isRecognitionAvailable(svc)) {
            state("Telefonda nutq tanish xizmati yo'q — Play Market'dan «Google» ilovasini o'rnating/yangilang")
            return
        }
        running = true
        muteSys(true)
        sr = recognizer().also { it.setRecognitionListener(this) }
        svc.tts.onDone = { speaking = false; listenSoon(300) }
        state("🎙 Tinglamoqda — «HAMROH, …» deb buyruq bering")
        listen()
    }

    fun stop() {
        running = false
        if (sysMuted) muteSys(false)
        main.removeCallbacksAndMessages(null)
        try { sr?.destroy() } catch (_: Exception) {}
        sr = null
        try { player?.release() } catch (_: Exception) {}
    }

    private fun listenSoon(ms: Long) {
        main.removeCallbacksAndMessages(null)
        main.postDelayed({ listen() }, ms)
    }

    private fun listen() {
        if (!running || speaking) return
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 8)
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)          // shovqinda uyg'otuvchini ertaroq ilg'ash uchun
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, false)
        lang?.let { i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, it) }
        i
            .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, svc.packageName)
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1200L)
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1400L)
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS, 900L)
        handled = false
        if (!sysMuted && running) muteSys(true)
        try { sr?.startListening(i) } catch (_: Exception) { listenSoon(3000) }
    }

    override fun onResults(results: Bundle?) {
        if (handled) { listenSoon(150); return }
        val list = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION) ?: arrayListOf()
        errors = 0
        act(list, final = true)
    }

    /** Uyg'otuvchi so'z va buyruqni aniqlab, bir marta ishga tushiradi. */
    private fun act(list: List<String>, final: Boolean) {
        if (handled || list.isEmpty()) { if (final) listenSoon(150); return }
        var cmd: String? = null
        for (t in list.take(8)) { cmd = splitWake(t); if (cmd != null) break }
        if (cmd == null && System.currentTimeMillis() < followUntil) cmd = list.firstOrNull()
        when {
            cmd == null -> if (final) listenSoon(150)         // uyg'otuvchi yo'q — jimgina qayta tinglaymiz
            cmd.isEmpty() -> {                                 // faqat "HAMROH" — javob beramiz (video/media ijrosida bezovta qilmaymiz)
                handled = true
                followUntil = System.currentTimeMillis() + FOLLOW_MS
                svc.sendVoiceState("🎙 Tinglamoqda", list.first())
                if (audio.isMusicActive) listenSoon(300) else speakLocal("Labbay")
            }
            else -> {
                handled = true
                followUntil = 0
                svc.sendVoiceState("🎙 Tinglamoqda", list.first())
                Bus.set(voice = "🗣 $cmd")
                svc.sendVoice(cmd)
                listenSoon(400)
            }
        }
    }

    override fun onError(error: Int) {
        if (error == 12 || error == 13) {                     // til qo'llanmaydi / yuklanmagan — telefon tilida tinglaymiz
            if (lang != null) { lang = null; state("🎙 Tinglamoqda (telefon tilida — o'zbekcha yo'q)"); listenSoon(300); return }
        }
        if (error != SpeechRecognizer.ERROR_NO_MATCH && error != SpeechRecognizer.ERROR_SPEECH_TIMEOUT) errors++
        if (errors == 8) state("Ovoz xatosi (kod $error) — Google ilovasini yangilang va unga mikrofon ruxsatini bering")
        val ms = when (error) {
            SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> 150L
            SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> { try { sr?.cancel() } catch (_: Exception) {}; 1500L }
            SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> { state("Mikrofon ruxsati yo'q — HAMROH → «Ruxsatlarni berish»"); return }
            SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> 5000L
            SpeechRecognizer.ERROR_CLIENT, 11 -> {                // xizmat uzildi — qayta yaratamiz
                try { sr?.destroy() } catch (_: Exception) {}
                sr = recognizer().also { it.setRecognitionListener(this) }
                2000L
            }
            else -> 1500L
        }
        listenSoon(ms)
    }

    fun speakLocal(text: String) {
        speaking = true
        if (sysMuted) muteSys(false)                 // javob eshitilishi uchun jimlikni ochamiz
        try { sr?.cancel() } catch (_: Exception) {}
        svc.tts.say(text)
    }

    /** Serverdan kelgan javob: MP3 bo'lsa — o'sha, bo'lmasa telefon ovozi. */
    fun onSay(m: JSONObject) {
        val text = m.optString("speech", m.optString("text"))
        if (m.optBoolean("savol")) followUntil = System.currentTimeMillis() + FOLLOW_MS + 30_000
        val b64 = m.optString("audio_b64", "")
        speaking = true
        if (sysMuted) muteSys(false)
        try { sr?.cancel() } catch (_: Exception) {}
        if (b64.isEmpty() || b64 == "null") { svc.tts.say(text); return }
        try {
            val f = File(svc.cacheDir, "javob.mp3")
            f.writeBytes(Base64.decode(b64, Base64.DEFAULT))
            player?.release()
            player = MediaPlayer().apply {
                setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                setDataSource(f.absolutePath)
                setOnCompletionListener {
                    speaking = false
                    if (m.optBoolean("savol")) followUntil = System.currentTimeMillis() + FOLLOW_MS
                    listenSoon(300)
                }
                prepare()
                start()
            }
        } catch (_: Exception) {
            svc.tts.say(text)
        }
    }

    override fun onReadyForSpeech(params: Bundle?) {}
    override fun onBeginningOfSpeech() {}
    override fun onRmsChanged(rmsdB: Float) {}
    override fun onBufferReceived(buffer: ByteArray?) {}
    override fun onEndOfSpeech() {}
    override fun onPartialResults(partialResults: Bundle?) {
        if (handled) return
        val list = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION) ?: return
        // Buyruqni faqat uyg'otuvchidan keyingi so'z aniq bo'lsa ishga tushiramiz (shovqinda erta javob)
        for (t in list.take(3)) { val c = splitWake(t); if (c != null && c.isNotEmpty()) { try { sr?.stopListening() } catch (_: Exception) {}; act(list, final = false); break } }
    }
    override fun onEvent(eventType: Int, params: Bundle?) {}
}
