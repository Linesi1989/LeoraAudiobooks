"""Clean SF-Style Studio Sound Catalog for LeoraAudiobooks (28 Ambiences + 16 Spaces + 40 Foley SFX)."""
from __future__ import annotations

from pathlib import Path
import re

VOICE_AUDIO_ROOT = Path.home() / ".local/share/leoos/voice_audio"
AMBIENCE_DIR = VOICE_AUDIO_ROOT / "ambience"
SPACES_DIR = VOICE_AUDIO_ROOT / "spaces"
SFX_DIR = VOICE_AUDIO_ROOT / "sfx"

AMBIENCES: list[tuple[str, str, str]] = [
    ("calm", "Lectura Serena · Piano", r""),
    ("latin_pueblo", "Pueblo Latinoamericano", r"pueblo|plaza|guitarra|aldea|campesino|hacienda|vereda"),
    ("andean_paramo", "Páramo y Cordillera Andina", r"andes|páramo|cordillera|montaña|cumbre|nieve|neblina"),
    ("melancholy", "Drama y Cuerdas", r"lágrima|llor|triste|melancol|despedida|soledad|ausencia"),
    ("rain_nostalgia", "Tarde de Lluvia", r"lluvia|llover|gotas|ventana|paraguas|llovizna"),
    ("mystery", "Misterio Noir · Chelo", r"misterio|secreto|sospech|enigma|pista|sombra|crimen|detective"),
    ("terror", "Terror Gótico · Órgano", r"terror|horror|fantasma|espectro|cadáver|sangre|cripta|cementerio|pesadilla"),
    ("epic", "Batalla Épica y Coro", r"héroe|victoria|gloria|leyenda|trono|reino|conquista|destino"),
    ("war_drums", "Tambores de Guerra", r"guerra|batalla|ejército|combate|cañón|soldado|asedio|trinchera"),
    ("fantasy", "Fantasía Medieval · Laúd", r"castillo|caballero|dragón|espada|rey|princesa|torreón|medieval"),
    ("magic_forest", "Bosque Encantado · Arpa", r"bosque|selva|árbol|hada|hechizo|magia|sendero|estrellas"),
    ("storm", "Tormenta Dramática", r"tormenta|tempestad|huracán|trueno|relámpago|vendaval"),
    ("fireplace", "Biblioteca con Chimenea", r"chimenea|biblioteca|vela|salón|hogar|lámpara|estudio|butaca"),
    ("cafe", "Café Literario Bohemio", r"café|tertulia|cafetería|bistró|mesa|taza|bohemio"),
    ("detective_jazz", "Medianoche Jazz Noir", r"whisky|bar|callejón|oficina|humo|investigador|cigarr"),
    ("tavern", "Taberna Antigua", r"taberna|posada|mesón|jarra|vino|cerveza|cantina"),
    ("cathedral", "Catedral · Órgano Sacro", r"catedral|iglesia|claustro|templo|monasterio|altar|convento|rezar"),
    ("royal_palace", "Corte y Palacio Real", r"palacio|corte|salón de baile|duque|conde|corona|nobleza"),
    ("jungle", "Selva Tropical", r"selva|jungla|trópico|río amazonas|liana|palmera|calor húmedo"),
    ("ocean", "Travesía en Alta Mar", r"mar|océano|barco|navío|capitán|ola|puerto|isla|velero"),
    ("desert", "Desierto y Oriente", r"desierto|duna|arena|caravana|oasis|sol abrasador|camello"),
    ("train_night", "Tren Nocturno", r"tren|vagón|locomotora|estación|rieles|ferrocarril|andén"),
    ("childhood_box", "Recuerdo de Infancia", r"infancia|niño|niña|juguete|abuela|cuento|recuerdo|cuna"),
    ("ruins_echo", "Ruinas Olvidadas", r"ruinas|abandonad|escombros|templo antiguo|polvo|desolad"),
    ("underworld", "Abismo Subterráneo", r"abismo|caverna|cueva|subterráneo|túnel|infierno|profundidad"),
    ("scifi", "Ciencia Ficción · Cosmos", r"espacio|nave|galaxia|planeta|estrella|órbita|cosmos|futuro"),
    ("cyber_pulse", "Thriller Cibernético", r"ciber|servidor|hacker|código|neón|robot|circuito|matriz"),
    ("sunrise_hope", "Amanecer de Esperanza", r"amanecer|alba|esperanza|aurora|nuevo día|sol naciente|luz"),
]

SPACES: list[tuple[str, str]] = [
    ("room_quiet", "Habitación Silenciosa"),
    ("hearth_indoor", "Salón con Chimenea"),
    ("clock_study", "Estudio con Reloj"),
    ("rain_window_indoor", "Lluvia en la Ventana"),
    ("rain_outdoor", "Lluvia en Exterior"),
    ("storm_outdoor", "Tormenta Abierta"),
    ("forest_day", "Bosque de Día"),
    ("night_countryside", "Campo Nocturno"),
    ("river_valley", "Valle y Río"),
    ("ocean_coast", "Costa y Olas"),
    ("ship_deck", "Cubierta de Barco"),
    ("desert_wind", "Viento del Desierto"),
    ("mountain_wind", "Viento de Montaña"),
    ("stone_hall", "Salón de Piedra"),
    ("city_distant", "Ciudad a lo Lejos"),
    ("spaceship_hum", "Cabina Espacial"),
]

SFX_CATALOG: list[tuple[str, str, str]] = [
    ("thunder", "Trueno", r"\b(trueno|truenos|relámpago|rayo)\b"),
    ("heavy_storm", "Tormenta Fuerte", r"\b(tempestad|aguacero|tormenta)\b"),
    ("rain", "Lluvia", r"\b(lluvia|llovía|llover|chaparrón)\b"),
    ("cold_wind", "Viento Helado", r"\b(viento|ráfaga|brisa helada|vendaval)\b"),
    ("fire", "Fuego y Llamas", r"\b(fuego|llamas|chimenea|hoguera|ardía)\b"),
    ("campfire_crickets", "Fogata Nocturna", r"\b(fogata|campamento|grillos)\b"),
    ("creaking_door", "Puerta Chirriante", r"\b(chirri|bisagra|abrió.*puerta|entreabrió)\b"),
    ("door_slam", "Portazo", r"\b(portazo|cerró de golpe|azotó la puerta)\b"),
    ("door_knock", "Golpes en Puerta", r"\b(llamó a la puerta|tocó la puerta|golpeó la puerta|nudillos)\b"),
    ("key_lock", "Llave y Cerradura", r"\b(llave|cerradura|cerrojo|candado)\b"),
    ("footsteps", "Pasos", r"\b(pasos|caminaba|caminó|pisadas)\b"),
    ("footsteps_wood", "Pasos en Madera", r"\b(crujía el suelo|tablones|escalera de madera)\b"),
    ("footsteps_gravel", "Pasos en Grava", r"\b(grava|piedras|sendero de tierra)\b"),
    ("running_steps", "Correr / Huida", r"\b(corrió|corriendo|huyó|escapó|carrera)\b"),
    ("horse_gallop", "Galope de Caballo", r"\b(galope|cabalg|corcel|jinete)\b"),
    ("horse_neigh", "Relincho", r"\b(relinch|caballo)\b"),
    ("carriage_wheels", "Carruaje", r"\b(carruaje|carroza|diligencia|cochero)\b"),
    ("bicycle_chain", "Bicicleta", r"\b(bicicleta|pedales|cadena)\b"),
    ("bell", "Campana de Iglesia", r"\b(campana|campanada|campanario|tañido)\b"),
    ("town_bell", "Campana del Pueblo", r"\b(doce campanadas|torre del reloj|repique)\b"),
    ("clock_tick", "Tic-Tac Reloj", r"\b(reloj|tic-tac|péndulo|minutos|segundos)\b"),
    ("heartbeat", "Latido de Corazón", r"\b(corazón|latido|latía|pulso|palpit)\b"),
    ("heavy_breath", "Respiración Agitada", r"\b(respiración|jadeo|jadeaba|aliento|suspiro)\b"),
    ("ghost_whisper", "Susurro Fantasmal", r"\b(susurro|espectro|fantasma|aparición|voz lejana)\b"),
    ("wolf_howl", "Aullido de Lobo", r"\b(lobo|aullido|aulló|manada)\b"),
    ("owl_hoot", "Búho Nocturno", r"\b(búho|lechuza|ulular)\b"),
    ("crow_caw", "Cuervo", r"\b(cuervo|graznido|graznó)\b"),
    ("forest_birds", "Aves del Bosque", r"\b(pájaros|aves|cantaban|trino|gorjeo)\b"),
    ("ocean_waves", "Olas del Mar", r"\b(olas|oleaje|rompiente|marea|acantilado)\b"),
    ("river_stream", "Río / Arroyo", r"\b(río|arroyo|riachuelo|cascada|corriente)\b"),
    ("train_whistle", "Silbato de Tren", r"\b(silbato|locomotora|tren|ferrocarril)\b"),
    ("crowd_murmur", "Murmullo Multitud", r"\b(multitud|gentío|murmullo|plaza llena|mercado)\b"),
    ("cannon_shot", "Cañonazo / Disparo", r"\b(cañón|disparo|explosión|estallido|bala|pistola)\b"),
    ("sword_clash", "Choque de Espadas", r"\b(espada|acero|hoja|duelo|esgrima|sable)\b"),
    ("arrow_whoosh", "Flecha en Vuelo", r"\b(flecha|arco|saeta|silbó por el aire)\b"),
    ("chains_rattle", "Cadenas", r"\b(cadenas|grilletes|eslabones|calabozo)\b"),
    ("glass_break", "Cristal Roto", r"\b(cristal|vidrio|copa.*rompió|estalló en pedazos)\b"),
    ("magic_chime", "Destello Mágico", r"\b(magia|hechizo|encantamiento|destello|varita|brillo)\b"),
    ("typewriter_click", "Máquina de Escribir", r"\b(máquina de escribir|teclas|carta|manuscrito)\b"),
    ("page_turn", "Pasar Página", r"\b(página|hoja|pergamino|abrió el libro)\b"),
]

AMBIENCE_LABELS = {aid: lbl for aid, lbl, _ in AMBIENCES}
SPACE_LABELS = {f"space:{sid}": lbl for sid, lbl in SPACES}
SFX_LABELS = {sid: lbl for sid, lbl, _ in SFX_CATALOG}


def resolve_bg_track(track_id: str) -> tuple[Path | None, str]:
    tid = str(track_id or "calm").strip()
    if tid.startswith("space:"):
        clean = re.sub(r"[^a-z0-9_]", "", tid.split(":", 1)[1].lower())
        p = SPACES_DIR / f"{clean}.mp3"
        if p.is_file():
            return p, SPACE_LABELS.get(f"space:{clean}", clean)
    clean = re.sub(r"[^a-z0-9_]", "", tid.lower())
    p = AMBIENCE_DIR / f"{clean}.mp3"
    if p.is_file():
        return p, AMBIENCE_LABELS.get(clean, clean)
    fallback = AMBIENCE_DIR / "calm.mp3"
    return (fallback if fallback.is_file() else None), AMBIENCE_LABELS["calm"]


def detect_scene_mood(text: str) -> tuple[str, str]:
    low = str(text or "").lower()
    for aid, label, pattern in AMBIENCES:
        if pattern and re.search(pattern, low):
            return aid, label
    return "calm", AMBIENCE_LABELS["calm"]


def detect_paragraph_sfx(text: str) -> list[tuple[str, str]]:
    low = str(text or "").lower()
    hits: list[tuple[str, str]] = []
    for sid, label, pattern in SFX_CATALOG:
        if pattern and re.search(pattern, low):
            if (SFX_DIR / f"{sid}.mp3").is_file():
                hits.append((sid, label))
                if len(hits) >= 2:
                    break
    return hits
