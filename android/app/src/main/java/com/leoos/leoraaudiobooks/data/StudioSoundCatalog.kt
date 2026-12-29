package com.leoos.leoraaudiobooks.data

import com.leoos.leoraaudiobooks.R

data class SoundEntry(
    val id: String,
    val label: String,
    val rawRes: Int,
    val regex: Regex?
)

object StudioSoundCatalog {

    val AMBIENCES: List<SoundEntry> = listOf(
        SoundEntry("calm", "Lectura Serena y Piano", R.raw.amb_calm, null),
        SoundEntry("fireplace", "Biblioteca con Chimenea", R.raw.amb_fireplace, Regex("chimenea|fuego|biblioteca|libro|vela|lámpara|hogar|salón")),
        SoundEntry("rain_nostalgia", "Lluvia y Nostalgia", R.raw.amb_rain_nostalgia, Regex("lluvia|llovía|gotas|ventana|paraguas|nostalg|lágrima")),
        SoundEntry("storm", "Tormenta Dramática", R.raw.amb_storm, Regex("tormenta|tempestad|huracán|trueno|relámpago|vendaval")),
        SoundEntry("mystery", "Misterio Noir y Chelo", R.raw.amb_mystery, Regex("sombra|secreto|misterio|susurr|medianoche|corredor|enigma|detective")),
        SoundEntry("terror", "Terror Gótico y Órgano", R.raw.amb_terror, Regex("terror|horror|fantasma|espectro|cadáver|sangre|cripta|cementerio|pesadilla")),
        SoundEntry("epic", "Batalla Épica y Coro", R.raw.amb_epic, Regex("batalla|espada|guerra|héroe|combate|ejército|victoria|gloria")),
        SoundEntry("fantasy", "Fantasía Medieval y Laúd", R.raw.amb_fantasy, Regex("castillo|caballero|dragón|reino|princesa|torreón|bosque|magia|hechizo")),
        SoundEntry("cathedral", "Catedral Sagrada y Órgano", R.raw.amb_cathedral, Regex("catedral|iglesia|claustro|campana|templo|monasterio|altar|convento")),
        SoundEntry("ocean", "Travesía en Alta Mar", R.raw.amb_ocean, Regex("mar|océano|barco|navío|capitán|olas|puerto|isla|velero")),
        SoundEntry("latin_pueblo", "Pueblo Latinoamericano", R.raw.amb_latin_pueblo, Regex("pueblo|plaza|guitarra|aldea|hacienda|camino|vereda|campo")),
        SoundEntry("cafe", "Café Literario Bohemio", R.raw.amb_cafe, Regex("café|tertulia|ciudad|bar|taberna|música|piano|mesa"))
    )

    val SFX_LIST: List<SoundEntry> = listOf(
        SoundEntry("thunder", "Trueno", R.raw.sfx_thunder, Regex("""\b(trueno|truenos|relámpago|rayo)\b""")),
        SoundEntry("rain", "Lluvia", R.raw.sfx_rain, Regex("""\b(lluvia|llovía|llover|aguacero)\b""")),
        SoundEntry("fire", "Fuego / Llamas", R.raw.sfx_fire, Regex("""\b(fuego|llamas|chimenea|hoguera)\b""")),
        SoundEntry("creaking_door", "Puerta Chirriante", R.raw.sfx_creaking_door, Regex("""\b(chirri|bisagra|abrió.*puerta|entreabrió)\b""")),
        SoundEntry("door_knock", "Golpes en Puerta", R.raw.sfx_door_knock, Regex("""\b(llamó a la puerta|tocó la puerta|golpeó la puerta|nudillos)\b""")),
        SoundEntry("footsteps", "Pasos", R.raw.sfx_footsteps, Regex("""\b(pasos|pisadas|caminaba|corrió|escalera)\b""")),
        SoundEntry("bell", "Campana", R.raw.sfx_bell, Regex("""\b(campana|campanada|campanario|tañido)\b""")),
        SoundEntry("clock_tick", "Tic-Tac Reloj", R.raw.sfx_clock_tick, Regex("""\b(reloj|tic-tac|péndulo|medianoche)\b""")),
        SoundEntry("heartbeat", "Latido Corazón", R.raw.sfx_heartbeat, Regex("""\b(corazón|latido|latía|pulso|palpit)\b""")),
        SoundEntry("wolf_howl", "Aullido Lobo", R.raw.sfx_wolf_howl, Regex("""\b(lobo|aullido|aulló|bosque nocturno)\b""")),
        SoundEntry("ocean_waves", "Olas del Mar", R.raw.sfx_ocean_waves, Regex("""\b(olas|oleaje|mar|acantilado|playa)\b""")),
        SoundEntry("sword_clash", "Espadas / Duelo", R.raw.sfx_sword_clash, Regex("""\b(espada|acero|duelo|sable|batalla)\b"""))
    )

    fun ambienceById(id: String): SoundEntry =
        AMBIENCES.firstOrNull { it.id == id } ?: AMBIENCES.first()

    fun sfxById(id: String): SoundEntry? =
        SFX_LIST.firstOrNull { it.id == id }

    fun detectMood(text: String): SoundEntry {
        val low = text.lowercase()
        return AMBIENCES.firstOrNull { it.regex?.containsMatchIn(low) == true } ?: AMBIENCES.first()
    }

    fun detectSfx(text: String): SoundEntry? {
        val low = text.lowercase()
        return SFX_LIST.firstOrNull { it.regex?.containsMatchIn(low) == true }
    }
}
