package com.leoos.leoraaudiobooks.data

import com.leoos.leoraaudiobooks.model.ChapterItem
import com.leoos.leoraaudiobooks.model.CharacterCast
import com.leoos.leoraaudiobooks.model.DramaticSegment
import com.leoos.leoraaudiobooks.model.SpeechChunk

data class BookAnalysisResult(
    val povSummary: String,
    val isFirstPerson: Boolean,
    val segments: List<DramaticSegment>,
    val cast: List<CharacterCast>
)

object CastEngine {
    private const val VERBS =
        "dijo|pregunt[óo]|respondi[óo]|susurr[óo]|exclam[óo]|explic[óo]|murmur[óo]|grit[óo]|" +
            "a[ñn]adi[óo]|contest[óo]|dec[íi]a|replic[óo]|interrumpi[óo]|musit[óo]|orden[óo]|coment[óo]|insisti[óo]"

    private val attrRe = Regex(
        """\b(?:$VERBS)\s+(?:(?:el|la|un|una|su|mi)\s+)?((?:(?:don|do[ñn]a|señor|señora|señorita|monsieur|madame|coronel|maestro|maestra|capit[áa]n|doctor|doctora|padre|madre|abuelo|abuela|princesa|conde|condesa)\s+)?[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,18}(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,18})?)"""
    )
    private val preAttrRe = Regex("""([A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,18})\s+(?:$VERBS)\b""")
    private val dashStartRe = Regex("""^\s*[—–\-]\s*""")
    private val quoteSplitRe = Regex("""(«[^»]{2,}»|“[^”]{2,}”|"[^"]{2,}")""")
    private val firstPersonRe = Regex("""\b(yo|me|mi|mis|conmigo|vi|sentí|pensé|dije|caminé|estaba yo|recuerdo|mi madre|mi padre)\b""", RegexOption.IGNORE_CASE)

    private val stopWords = setOf(
        "aquel", "aquella", "este", "esta", "ese", "esa", "pero", "cuando", "entonces", "mientras",
        "donde", "como", "porque", "aunque", "luego", "después", "antes", "ahora", "siempre", "nunca",
        "solo", "sólo", "todo", "toda", "todos", "nada", "nadie", "alguien", "quien", "quién",
        "uno", "una", "dos", "tres", "sin", "con", "para", "por", "sobre", "entre", "desde", "hasta",
        "señor", "señora", "señorita", "don", "doña", "dios", "noche", "día", "casa", "ciudad",
        "joven", "viejo", "hombre", "mujer", "ella", "él", "sí", "no", "bien", "mal", "muy", "más"
    )

    private val femHints = setOf(
        "elena", "sofía", "sofia", "maría", "maria", "mary", "ana", "clara", "laura", "isabel",
        "abuela", "bisabuela", "madre", "mamá", "lucía", "valeria", "camila", "hermana", "tía",
        "doña", "señora", "señorita", "madame", "princesa", "condesa", "reina", "berenice", "greta", "julia", "marta", "sara"
    )
    private val elderHints = listOf("abuelo", "abuela", "anciano", "anciana", "viejo", "maestro", "coronel", "princesa", "don ", "doña ", "monsieur", "madame", "poirot", "doctor")
    private val pitchTiers = listOf(0.0f, -0.11f, +0.10f, -0.19f, +0.17f, -0.06f, +0.06f)

    private val colors = listOf(
        0xFF38BDF8.toInt(), 0xFFF472B6.toInt(), 0xFF34D399.toInt(),
        0xFFA78BFA.toInt(), 0xFFFB923C.toInt(), 0xFFFACC15.toInt(), 0xFF2DD4BF.toInt()
    )

    private fun extractRawName(text: String): String {
        val raw = attrRe.find(text)?.groupValues?.getOrNull(1)
            ?: preAttrRe.find(text)?.groupValues?.getOrNull(1)
            ?: return ""
        val toks = raw.trim().split(Regex("\\s+")).filter { it.lowercase() !in stopWords }
        if (toks.isEmpty()) return ""
        val cand = toks.take(2).joinToString(" ").trim(' ', ',', '.', ';', ':')
        return if (cand.length < 3 || cand.lowercase() in stopWords) "" else cand.replaceFirstChar { it.uppercase() }
    }

    private fun splitDashIncisos(para: String, speaker: String): List<Pair<String, String>> {
        val body = dashStartRe.replaceFirst(para, "").trim()
        val parts = body.split(Regex("""\s*[—–]\s*""")).map { it.trim() }.filter { it.isNotBlank() }
        if (parts.size <= 1) return listOf(speaker to body)
        return parts.mapIndexedNotNull { idx, p ->
            val txt = p.trimStart('.', ',', ';', ':', ' ')
            if (txt.isBlank()) null else (if (idx % 2 == 1) "Narrador" else speaker) to txt
        }.ifEmpty { listOf(speaker to body) }
    }

    private fun splitQuoted(para: String, speaker: String): List<Pair<String, String>> {
        val out = mutableListOf<Pair<String, String>>()
        var last = 0
        quoteSplitRe.findAll(para).forEach { m ->
            val before = para.substring(last, m.range.first).trim()
            if (before.isNotBlank()) out.add("Narrador" to before)
            val inner = m.value.drop(1).dropLast(1).trim()
            if (inner.isNotBlank()) out.add(speaker to inner)
            last = m.range.last + 1
        }
        val tail = para.substring(last).trim()
        if (tail.isNotBlank()) out.add("Narrador" to tail)
        return out.ifEmpty { listOf("Narrador" to para) }
    }

    fun analyzeBookChapter(
        allChapters: List<ChapterItem>,
        chapterIndex: Int,
        availableVoices: List<String> = emptyList(),
        maleVoices: List<String> = emptyList(),
        femaleVoices: List<String> = emptyList(),
        narratorVoice: String = "",
        overrides: Map<String, CharacterCast> = emptyMap()
    ): BookAnalysisResult {
        val allParas = allChapters.flatMap { it.paragraphs }
        val narrSample = allParas.filterNot { dashStartRe.containsMatchIn(it) }.take(70).joinToString(" ")
        val fpHits = firstPersonRe.findAll(narrSample).count()
        val words = narrSample.split(Regex("\\s+")).size.coerceAtLeast(1)
        val isFirstPerson = (fpHits.toFloat() / words) >= 0.028f && fpHits >= 10

        // PASS 1: Whole-book character frequency + alias merging (e.g. Poirot -> Hércules Poirot)
        val counts = LinkedHashMap<String, Int>()
        val contexts = HashMap<String, StringBuilder>()
        allParas.forEach { para ->
            val name = extractRawName(para)
            if (name.isNotBlank() && name != "Narrador") {
                counts[name] = (counts[name] ?: 0) + 1
                val sb = contexts.getOrPut(name) { StringBuilder() }
                if (sb.length < 360) sb.append(' ').append(para.take(140))
            }
        }

        val multiNames = counts.keys.filter { it.contains(" ") }
        val aliasMap = HashMap<String, String>()
        counts.keys.forEach { n ->
            if (!n.contains(" ")) {
                val parent = multiNames.firstOrNull { mn -> mn.lowercase().split(" ").contains(n.lowercase()) }
                aliasMap[n.lowercase()] = parent ?: n
            } else {
                aliasMap[n.lowercase()] = n
            }
        }
        fun canonical(raw: String): String = aliasMap[raw.lowercase()] ?: raw

        val orderedChars = counts.entries
            .groupBy { canonical(it.key) }
            .mapValues { (_, list) -> list.sumOf { it.value } }
            .entries.sortedByDescending { it.value }
            .map { it.key }

        val castMap = LinkedHashMap<String, CharacterCast>()
        val nOv = overrides["Narrador"]
        castMap["Narrador"] = CharacterCast(
            name = if (isFirstPerson) "Narrador (Protagonista)" else "Narrador",
            colorInt = colors[0],
            role = "narrator",
            voiceName = nOv?.voiceName?.ifBlank { narratorVoice } ?: narratorVoice,
            pitch = nOv?.pitch ?: 1.00f,
            rateMult = nOv?.rateMult ?: 1.00f,
            lines = 0
        )

        val charOrder = mutableListOf<String>()
        var mCount = 0
        var fCount = 0

        fun register(rawName: String): CharacterCast {
            val cname = canonical(rawName)
            castMap[cname]?.let { return it }
            val low = cname.lowercase()
            val ctx = (contexts[cname]?.toString() ?: "").lowercase()
            val firstTok = low.split(" ").firstOrNull() ?: low
            val isFem = femHints.any { low.contains(it) } ||
                (firstTok.endsWith("a") && firstTok !in setOf("luca", "borja", "garcía")) ||
                ctx.contains("señora $firstTok") || ctx.contains("señorita $firstTok") || ctx.contains("doña $firstTok")
            val isElder = elderHints.any { low.contains(it) || ctx.contains(it) }
            val slot = charOrder.size + 1
            val ov = overrides[cname]

            val genderPool = if (isFem) {
                femaleVoices.filter { it != narratorVoice }.ifEmpty { femaleVoices }
            } else {
                maleVoices.filter { it != narratorVoice }.ifEmpty { maleVoices }
            }
            val pool = genderPool.ifEmpty {
                availableVoices.filter { it != narratorVoice }.ifEmpty { availableVoices }
            }
            val idxInGender = if (isFem) fCount++ else mCount++
            val voicePick = if (pool.isNotEmpty()) pool[idxInGender % pool.size] else narratorVoice
            val hasDistinctVoice = voicePick.isNotBlank() && voicePick != narratorVoice
            val tier = idxInGender / pool.size.coerceAtLeast(1)
            val baseGenderPitch = if (hasDistinctVoice) {
                if (isFem) 1.06f else 0.94f
            } else {
                // Single-voice device fallback: widen timbre separation so dialogue is unmistakable
                if (isFem) 1.22f else 0.84f
            }
            val elderAdj = if (isElder) -0.11f else 0.0f
            val finalPitch = (baseGenderPitch + elderAdj + pitchTiers[tier % pitchTiers.size]).coerceIn(0.68f, 1.38f)

            val created = CharacterCast(
                name = cname,
                colorInt = colors[slot % colors.size],
                role = if (isFem) "female" else if (isElder) "elder" else "male",
                voiceName = ov?.voiceName?.ifBlank { voicePick } ?: voicePick,
                pitch = ov?.pitch ?: finalPitch,
                rateMult = ov?.rateMult ?: (if (isElder) 0.92f else if (isFem) 1.03f else 0.98f),
                lines = 0
            )
            castMap[cname] = created
            charOrder.add(cname)
            return created
        }

        orderedChars.take(26).forEach { register(it) }

        // PASS 2: Segment active chapter with inciso separation & speaker alternation
        val paras = allChapters.getOrNull(chapterIndex)?.paragraphs ?: emptyList()
        var lastChar = ""
        var prevChar = ""

        val segs = paras.mapIndexed { idx, para ->
            val clean = para.trim()
            val isDash = dashStartRe.containsMatchIn(clean)
            val hasQuote = quoteSplitRe.containsMatchIn(clean)
            val isDlg = isDash || hasQuote

            val speaker = if (isDlg) {
                val found = extractRawName(clean)
                when {
                    found.isNotBlank() -> {
                        val c = canonical(found)
                        if (c != lastChar) prevChar = lastChar
                        lastChar = c
                        c
                    }
                    lastChar.isNotBlank() && prevChar.isNotBlank() && prevChar != lastChar -> {
                        val pick = prevChar; prevChar = lastChar; lastChar = pick; pick
                    }
                    lastChar.isNotBlank() -> {
                        val other = charOrder.firstOrNull { it != lastChar } ?: lastChar
                        prevChar = lastChar; lastChar = other; other
                    }
                    else -> {
                        val pick = if (isFirstPerson) "Narrador" else (charOrder.firstOrNull() ?: "Personaje 1")
                        lastChar = pick; pick
                    }
                }
            } else "Narrador"

            val rawChunks = when {
                isDash -> splitDashIncisos(clean, speaker)
                hasQuote -> splitQuoted(clean, speaker)
                else -> listOf("Narrador" to clean)
            }

            val speechChunks = rawChunks.map { (spkName, chunkText) ->
                val ch = register(spkName)
                castMap[ch.name] = ch.copy(lines = ch.lines + 1)
                SpeechChunk(ch.name, chunkText, ch.colorInt, ch.voiceName, ch.pitch, ch.rateMult)
            }

            val main = register(speaker)
            val mood = StudioSoundCatalog.detectMood(clean)
            val sfx = StudioSoundCatalog.detectSfx(clean)
            DramaticSegment(
                index = idx, text = clean, speaker = main.name, colorInt = main.colorInt,
                role = main.role, voiceName = main.voiceName, pitch = main.pitch, rateMult = main.rateMult,
                moodId = mood.id, moodLabel = mood.label, sfxId = sfx?.id ?: "", sfxLabel = sfx?.label ?: "",
                isDialogue = isDlg, chunks = speechChunks
            )
        }

        val povTxt = if (isFirstPerson) "1ª Persona (Narrador = Protagonista)" else "3ª Persona"
        val vCount = availableVoices.size
        val summary = "$povTxt · ${castMap.size - 1} personajes (${mCount}H / ${fCount}M) · $vCount voces"
        return BookAnalysisResult(summary, isFirstPerson, segs, castMap.values.toList())
    }
}
