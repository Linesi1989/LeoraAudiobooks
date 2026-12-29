package com.leoos.leoraaudiobooks.player

import android.content.Context
import android.content.Intent
import android.media.MediaPlayer
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import com.leoos.leoraaudiobooks.data.StudioSoundCatalog
import com.leoos.leoraaudiobooks.model.AudiobookState
import com.leoos.leoraaudiobooks.model.DramaticSegment
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import java.util.Locale

object AudiobookEngine {
    private const val PREFS = "leora_audiobooks_prefs"
    private val mainHandler = Handler(Looper.getMainLooper())
    private var appCtx: Context? = null
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private var activeEnginePkg = ""
    private var spanishVoices: List<Voice> = emptyList()
    private var voiceInfos: List<VoiceInfo> = emptyList()
    private var onVoicesReadyListener: ((Int) -> Unit)? = null

    private var ambPlayer: MediaPlayer? = null
    private var currentMood = ""

    private var bookTitle = "Leora Audiobooks"
    private var chapterTitle = ""
    private var segments: List<DramaticSegment> = emptyList()
    private var index = 0
    private var chunkIndex = 0
    private var playing = false
    private var speed = 1.0f
    private var pitchOffset = 0.0f // -0.35f .. +0.35f
    private var narratorVoiceName = ""
    private var ambienceOn = true
    private var manualMoodId = "auto"
    private var ambVolume = 0.26f
    private var sfxOn = true
    private var sfxVolume = 0.65f
    private var lastSfxLabel = "SFX: Listo"
    private val sleepTask = Runnable { pause() }

    private val _state = MutableStateFlow(AudiobookState())
    val state: StateFlow<AudiobookState> = _state

    fun setOnVoicesReadyListener(listener: ((Int) -> Unit)?) {
        onVoicesReadyListener = listener
        if (ttsReady) {
            mainHandler.post { listener?.invoke(voiceInfos.size) }
        }
    }

    fun init(context: Context) {
        val ctx = context.applicationContext
        appCtx = ctx
        if (tts != null) {
            refreshVoices()
            return
        }
        loadPrefs(ctx)
        val preferred = VoiceCatalogHelper.resolvePreferredEngine(ctx, activeEnginePkg)
        initTtsWithEngine(ctx, preferred, allowFallback = true)
    }

    private fun initTtsWithEngine(ctx: Context, enginePkg: String, allowFallback: Boolean) {
        ttsReady = false
        runCatching { tts?.stop(); tts?.shutdown() }
        tts = null

        val listener = TextToSpeech.OnInitListener { status ->
            if (status == TextToSpeech.SUCCESS) {
                activeEnginePkg = enginePkg.ifBlank { runCatching { tts?.defaultEngine ?: "" }.getOrDefault("") }
                tts?.language = Locale("es", "ES")
                ttsReady = true
                tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(utteranceId: String?) = Unit
                    @Deprecated("Deprecated in Java")
                    override fun onError(utteranceId: String?) {
                        mainHandler.post { if (playing) advanceNext() }
                    }
                    override fun onDone(utteranceId: String?) {
                        mainHandler.post { if (playing) advanceNext() }
                    }
                })
                refreshVoices()
            } else if (allowFallback && enginePkg.isNotBlank()) {
                initTtsWithEngine(ctx, "", allowFallback = false)
            }
        }
        tts = if (enginePkg.isNotBlank()) TextToSpeech(ctx, listener, enginePkg) else TextToSpeech(ctx, listener)
    }

    fun switchEngine(enginePkg: String) {
        val ctx = appCtx ?: return
        activeEnginePkg = enginePkg
        narratorVoiceName = ""
        savePrefs(ctx)
        initTtsWithEngine(ctx, enginePkg, allowFallback = true)
    }

    fun refreshVoices() {
        if (!ttsReady) return
        spanishVoices = VoiceCatalogHelper.extractSpanishVoices(tts)
        voiceInfos = VoiceCatalogHelper.classifyVoices(spanishVoices)
        if (narratorVoiceName.isBlank() || spanishVoices.none { it.name == narratorVoiceName }) {
            // Prefer first male local voice for narrator if available, else first voice
            narratorVoiceName = voiceInfos.firstOrNull { !it.isFemale && it.isLocal }?.id
                ?: voiceInfos.firstOrNull()?.id
                ?: ""
        }
        mainHandler.post { onVoicesReadyListener?.invoke(voiceInfos.size) }
    }

    fun getInstalledEngines(): List<Pair<String, String>> =
        runCatching {
            tts?.engines?.map { it.name to it.label } ?: emptyList()
        }.getOrDefault(emptyList())

    fun getActiveEngine(): String = activeEnginePkg
    fun getSpanishVoices(): List<Pair<String, String>> = voiceInfos.map { it.id to it.label }
    fun getSpanishVoiceNames(): List<String> = voiceInfos.map { it.id }
    fun getMaleVoiceNames(): List<String> = voiceInfos.filter { !it.isFemale }.map { it.id }
    fun getFemaleVoiceNames(): List<String> = voiceInfos.filter { it.isFemale }.map { it.id }
    fun getVoiceCount(): Int = voiceInfos.size
    fun getNarratorVoice(): String = narratorVoiceName
    fun getAmbVolumePercent(): Int = (ambVolume * 100).toInt()
    fun getSfxVolumePercent(): Int = (sfxVolume * 100).toInt()
    fun isSfxOn(): Boolean = sfxOn
    fun getManualMood(): String = manualMoodId
    fun getPitchOffset(): Float = pitchOffset
    fun getSpeed(): Float = speed

    fun setNarratorVoice(name: String) {
        narratorVoiceName = name
        appCtx?.let { savePrefs(it) }
        if (playing) speakCurrent()
    }

    fun setPitchOffset(delta: Float) {
        pitchOffset = delta.coerceIn(-0.35f, 0.35f)
        appCtx?.let { savePrefs(it) }
        emitState()
        if (playing) speakCurrent()
    }

    fun applyTimbrePreset(preset: TimbrePreset) {
        pitchOffset = preset.pitchDelta.coerceIn(-0.35f, 0.35f)
        speed = preset.speed.coerceIn(0.75f, 1.75f)
        appCtx?.let { savePrefs(it) }
        emitState()
        previewVoice(narratorVoiceName, 1.0f, "Perfil ${preset.label} activado en Leora Audiobooks.")
    }

    fun setAmbVolumePercent(pct: Int) {
        ambVolume = (pct.coerceIn(0, 90) / 100f)
        runCatching { ambPlayer?.setVolume(ambVolume, ambVolume) }
    }

    fun setSfxVolumePercent(pct: Int) {
        sfxVolume = (pct.coerceIn(10, 100) / 100f)
    }

    fun setSfxOn(enabled: Boolean) {
        sfxOn = enabled
        emitState()
    }

    fun setManualMood(moodId: String, previewNow: Boolean = false) {
        manualMoodId = moodId.ifBlank { "auto" }
        if (!ambienceOn) stopAmbience()
        else if (manualMoodId != "auto" && (previewNow || playing)) ensureAmbience(manualMoodId)
        else if (playing) segments.getOrNull(index)?.let { ensureAmbience(it.moodId) }
        emitState()
    }

    fun loadChapter(book: String, chapter: String, segs: List<DramaticSegment>, startIdx: Int = 0, keepPlaying: Boolean = false) {
        val wasPlaying = playing && keepPlaying
        stopInternal()
        bookTitle = book
        chapterTitle = chapter
        segments = segs
        index = startIdx.coerceIn(0, (segs.size - 1).coerceAtLeast(0))
        chunkIndex = 0
        emitState()
        if (wasPlaying) playFrom(index)
    }

    fun playFrom(idx: Int = index) {
        if (segments.isEmpty()) return
        index = idx.coerceIn(0, segments.lastIndex)
        chunkIndex = 0
        playing = true
        speakCurrent()
    }

    fun togglePlayPause() {
        if (playing) pause() else playFrom(index)
    }

    fun pause() {
        playing = false
        tts?.stop()
        stopAmbience()
        emitState()
        syncService()
    }

    fun next() {
        if (index + 1 < segments.size) {
            index += 1
            chunkIndex = 0
            if (playing) speakCurrent() else emitState()
        }
    }

    fun previous() {
        if (index > 0) {
            index -= 1
            chunkIndex = 0
            if (playing) speakCurrent() else emitState()
        }
    }

    fun setSpeed(newSpeed: Float) {
        speed = newSpeed.coerceIn(0.75f, 1.75f)
        appCtx?.let { savePrefs(it) }
        emitState()
        if (playing) speakCurrent()
    }

    fun toggleAmbience(): Boolean {
        ambienceOn = !ambienceOn
        if (!ambienceOn) stopAmbience() else if (playing) {
            val target = if (manualMoodId == "auto") segments.getOrNull(index)?.moodId ?: "calm" else manualMoodId
            ensureAmbience(target)
        }
        emitState()
        return ambienceOn
    }

    fun setSleepMinutes(mins: Int) {
        mainHandler.removeCallbacks(sleepTask)
        if (mins > 0) mainHandler.postDelayed(sleepTask, mins * 60_000L)
    }

    fun previewVoice(voiceName: String, pitch: Float, sample: String) {
        if (!ttsReady) return
        applyVoiceByName(voiceName.ifBlank { narratorVoiceName })
        tts?.setPitch((pitch + pitchOffset).coerceIn(0.55f, 1.65f))
        tts?.setSpeechRate(speed)
        tts?.speak(sample, TextToSpeech.QUEUE_FLUSH, null, "preview_voice")
    }

    fun playSfx(sfxId: String) {
        val ctx = appCtx ?: return
        val entry = StudioSoundCatalog.sfxById(sfxId) ?: return
        lastSfxLabel = entry.label
        emitState()
        runCatching {
            val mp = MediaPlayer.create(ctx, entry.rawRes) ?: return
            mp.setVolume(sfxVolume, sfxVolume)
            mp.setOnCompletionListener { runCatching { it.release() } }
            mp.start()
        }
    }

    private fun advanceNext() {
        val curChunks = segments.getOrNull(index)?.chunks ?: emptyList()
        if (chunkIndex + 1 < curChunks.size) {
            chunkIndex += 1
            speakCurrent()
            return
        }
        if (index + 1 < segments.size) {
            index += 1
            chunkIndex = 0
            speakCurrent()
        } else {
            pause()
        }
    }

    private fun applyVoiceByName(name: String) {
        if (name.isBlank()) return
        val found = spanishVoices.firstOrNull { it.name == name } ?: return
        runCatching { tts?.voice = found }
    }

    private fun speakCurrent() {
        val seg = segments.getOrNull(index) ?: return
        if (chunkIndex == 0) {
            val targetMood = if (manualMoodId == "auto") seg.moodId else manualMoodId
            if (ambienceOn) ensureAmbience(targetMood) else stopAmbience()
            if (sfxOn && seg.sfxId.isNotBlank()) playSfx(seg.sfxId) else lastSfxLabel = "SFX: Listo"
        }
        val ch = seg.chunks.getOrNull(chunkIndex)
        emitState()
        syncService()
        if (!ttsReady) return
        tts?.stop()
        val vName = ch?.voiceName?.ifBlank { narratorVoiceName } ?: seg.voiceName.ifBlank { narratorVoiceName }
        val pVal = ch?.pitch ?: seg.pitch
        val rVal = ch?.rateMult ?: seg.rateMult
        val txt = ch?.text ?: seg.text
        applyVoiceByName(vName)
        tts?.setPitch((pVal + pitchOffset).coerceIn(0.55f, 1.65f))
        tts?.setSpeechRate((speed * rVal).coerceIn(0.65f, 2.0f))
        val params = Bundle().apply { putString(TextToSpeech.Engine.KEY_PARAM_UTTERANCE_ID, "seg_${index}_$chunkIndex") }
        tts?.speak(txt, TextToSpeech.QUEUE_FLUSH, params, "seg_${index}_$chunkIndex")
    }

    private fun ensureAmbience(moodId: String) {
        val ctx = appCtx ?: return
        if (moodId == currentMood && ambPlayer?.isPlaying == true) return
        stopAmbience()
        val entry = StudioSoundCatalog.ambienceById(moodId)
        runCatching {
            val mp = MediaPlayer.create(ctx, entry.rawRes) ?: return
            mp.isLooping = true
            mp.setVolume(ambVolume, ambVolume)
            mp.start()
            ambPlayer = mp
            currentMood = entry.id
        }
    }

    private fun stopAmbience() {
        currentMood = ""
        runCatching { ambPlayer?.stop(); ambPlayer?.release() }
        ambPlayer = null
    }

    private fun stopInternal() {
        playing = false
        tts?.stop()
        stopAmbience()
    }

    private fun emitState() {
        val cur = segments.getOrNull(index)
        val activeChunk = cur?.chunks?.getOrNull(chunkIndex)
        val moodLabel = if (manualMoodId == "auto") cur?.moodLabel ?: "Lectura Serena"
        else StudioSoundCatalog.ambienceById(manualMoodId).label
        _state.value = AudiobookState(
            bookTitle = bookTitle, chapterTitle = chapterTitle,
            segmentIndex = index, totalSegments = segments.size,
            speaker = activeChunk?.speaker ?: (cur?.speaker ?: "Narrador"),
            moodLabel = moodLabel, lastSfxLabel = lastSfxLabel,
            isPlaying = playing, speed = speed, pitchOffset = pitchOffset,
            ambienceOn = ambienceOn, manualMoodId = manualMoodId, sfxOn = sfxOn
        )
    }

    private fun syncService() {
        val ctx = appCtx ?: return
        val intent = Intent(ctx, AudiobookService::class.java).apply { action = AudiobookService.ACTION_SYNC }
        runCatching {
            if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(intent) else ctx.startService(intent)
        }
    }

    private fun loadPrefs(ctx: Context) {
        val sp = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        narratorVoiceName = sp.getString("narrator_voice", "") ?: ""
        activeEnginePkg = sp.getString("tts_engine", "") ?: ""
        pitchOffset = sp.getFloat("pitch_offset", 0.0f).coerceIn(-0.35f, 0.35f)
        speed = sp.getFloat("speed", 1.0f).coerceIn(0.75f, 1.75f)
    }

    private fun savePrefs(ctx: Context) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString("narrator_voice", narratorVoiceName)
            .putString("tts_engine", activeEnginePkg)
            .putFloat("pitch_offset", pitchOffset)
            .putFloat("speed", speed)
            .apply()
    }
}
