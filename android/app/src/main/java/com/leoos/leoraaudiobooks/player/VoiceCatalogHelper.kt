package com.leoos.leoraaudiobooks.player

import android.content.Context
import android.content.Intent
import android.speech.tts.TextToSpeech
import android.speech.tts.Voice
import java.util.Locale

data class VoiceInfo(
    val id: String,
    val label: String,
    val isFemale: Boolean,
    val isLocal: Boolean
)

data class TimbrePreset(
    val id: String,
    val label: String,
    val pitchDelta: Float,
    val speed: Float
)

object VoiceCatalogHelper {
    const val GOOGLE_TTS_PKG = "com.google.android.tts"

    val TIMBRE_PRESETS = listOf(
        TimbrePreset("grave", "Narrador Grave", -0.18f, 0.94f),
        TimbrePreset("natural", "Cronista Natural", 0.00f, 1.00f),
        TimbrePreset("calida", "Narradora Cálida", +0.16f, 1.02f),
        TimbrePreset("epico", "Cine Épico", -0.12f, 0.90f),
        TimbrePreset("nocturno", "Susurro Nocturno", -0.06f, 0.86f)
    )

    // Known Google/Samsung/Android Spanish voice codes indicating male vs female timbre
    private val maleHints = listOf(
        "eef", "eed", "esd", "esf", "eeg", "sfg", "es-es-x-eef", "es-es-x-eed",
        "es-us-x-esd", "es-us-x-esf", "male", "hombre", "jorge", "alvaro", "diego", "carlos", "enrique", "miguel"
    )
    private val femaleHints = listOf(
        "eea", "eec", "sfb", "esc", "es-es-x-eea", "es-es-x-eec", "es-us-x-sfb", "es-us-x-esc",
        "female", "mujer", "elena", "monica", "lucia", "paloma", "dalia", "sofia", "maria", "conchita"
    )

    fun isPackageInstalled(ctx: Context, pkg: String): Boolean =
        runCatching { ctx.packageManager.getPackageInfo(pkg, 0); true }.getOrDefault(false)

    fun resolvePreferredEngine(ctx: Context, savedEngine: String): String {
        if (savedEngine.isNotBlank() && isPackageInstalled(ctx, savedEngine)) return savedEngine
        if (isPackageInstalled(ctx, GOOGLE_TTS_PKG)) return GOOGLE_TTS_PKG
        return ""
    }

    fun extractSpanishVoices(tts: TextToSpeech?): List<Voice> {
        val all = runCatching { tts?.voices?.toList() ?: emptyList() }.getOrDefault(emptyList())
        if (all.isEmpty()) return emptyList()
        val spanish = all.filter { v ->
            val lang = v.locale?.language?.lowercase(Locale.ROOT) ?: ""
            val name = v.name.lowercase(Locale.ROOT)
            lang == "es" || name.startsWith("es-") || name.startsWith("es_")
        }.filterNot { v ->
            runCatching { v.features?.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED) == true }.getOrDefault(false)
        }
        val base = spanish.ifEmpty {
            runCatching { listOfNotNull(tts?.defaultVoice) }.getOrDefault(emptyList())
        }
        return base.sortedWith(
            compareByDescending<Voice> { !it.isNetworkConnectionRequired }
                .thenBy { it.locale?.country ?: "" }
                .thenBy { it.name }
        )
    }

    fun classifyVoices(voices: List<Voice>): List<VoiceInfo> {
        return voices.mapIndexed { idx, v ->
            val low = v.name.lowercase(Locale.ROOT)
            val isFem = when {
                maleHints.any { low.contains(it) } -> false
                femaleHints.any { low.contains(it) } -> true
                else -> idx % 2 == 1
            }
            val region = when (v.locale?.country?.uppercase(Locale.ROOT)) {
                "ES" -> "España"
                "MX" -> "México"
                "US" -> "Latino EE.UU."
                "CO" -> "Colombia"
                "AR" -> "Argentina"
                "CL" -> "Chile"
                "PE" -> "Perú"
                else -> v.locale?.displayCountry?.ifBlank { "Español" } ?: "Español"
            }
            val genderLbl = if (isFem) "Femenina" else "Masculina"
            val modeLbl = if (v.isNetworkConnectionRequired) "HD Red" else "Local"
            VoiceInfo(
                id = v.name,
                label = "Voz ${idx + 1} · $region · $genderLbl ($modeLbl)",
                isFemale = isFem,
                isLocal = !v.isNetworkConnectionRequired
            )
        }
    }

    fun openInstallVoices(ctx: Context) {
        val intents = listOf(
            Intent(TextToSpeech.Engine.ACTION_INSTALL_TTS_DATA).apply { addFlags(Intent.FLAG_ACTIVITY_NEW_TASK) },
            Intent("com.android.settings.TTS_SETTINGS").apply { addFlags(Intent.FLAG_ACTIVITY_NEW_TASK) }
        )
        for (i in intents) {
            if (runCatching { ctx.startActivity(i); true }.getOrDefault(false)) return
        }
    }
}
