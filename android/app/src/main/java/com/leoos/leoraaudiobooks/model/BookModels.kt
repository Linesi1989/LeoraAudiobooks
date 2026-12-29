package com.leoos.leoraaudiobooks.model

data class ChapterItem(
    val title: String,
    val paragraphs: List<String>
)

data class BookItem(
    val id: String,
    val title: String,
    val author: String,
    val chapters: List<ChapterItem>
)

data class CharacterCast(
    val name: String,
    val colorInt: Int,
    val role: String,
    val voiceName: String = "",
    val pitch: Float = 1.0f,
    val rateMult: Float = 1.0f,
    val lines: Int = 0
)

data class SpeechChunk(
    val speaker: String,
    val text: String,
    val colorInt: Int,
    val voiceName: String,
    val pitch: Float,
    val rateMult: Float
)

data class DramaticSegment(
    val index: Int,
    val text: String,
    val speaker: String,
    val colorInt: Int,
    val role: String,
    val voiceName: String,
    val pitch: Float,
    val rateMult: Float,
    val moodId: String,
    val moodLabel: String,
    val sfxId: String,
    val sfxLabel: String,
    val isDialogue: Boolean,
    val chunks: List<SpeechChunk> = emptyList()
)

data class AudiobookState(
    val bookTitle: String = "Leora Audiobooks",
    val chapterTitle: String = "",
    val segmentIndex: Int = 0,
    val totalSegments: Int = 0,
    val speaker: String = "Narrador",
    val moodLabel: String = "Lectura Serena",
    val lastSfxLabel: String = "SFX: Listo",
    val isPlaying: Boolean = false,
    val speed: Float = 1.0f,
    val pitchOffset: Float = 0.0f,
    val ambienceOn: Boolean = true,
    val manualMoodId: String = "auto",
    val sfxOn: Boolean = true
)
