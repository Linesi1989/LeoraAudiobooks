package com.leoos.leoraaudiobooks.data

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import com.leoos.leoraaudiobooks.model.BookItem
import com.leoos.leoraaudiobooks.model.ChapterItem
import java.io.BufferedReader
import java.io.InputStreamReader
import java.util.zip.ZipInputStream

object BookParser {
    private val chapterRe = Regex("""^(?:cap[ií]tulo|chapter|parte|pr[oó]logo|ep[ií]logo)\b.*$""", RegexOption.IGNORE_CASE)
    private val pageNumRe = Regex("""^\s*(?:[-—–·•]*\s*(?:p[aá]g(?:ina)?\.?\s*)?\d{1,4}(?:\s*(?:de|/)\s*\d{1,4})?\s*[-—–·•]*|[ivxlcdm]{1,6})\s*$""", RegexOption.IGNORE_CASE)
    private val boilerplateRe = Regex("""(?:www\.[a-z0-9.-]+|https?://|epublibre|elejandria|lectulandia|todos\s+los\s+derechos\s+reservados|copyright|i\.?s\.?b\.?n\.?|libro\s+descargado\s+en)""", RegexOption.IGNORE_CASE)
    private val footnoteParaRe = Regex("""^\s*(?:\[\d{1,3}\]|\(\d{1,3}\)|[*†‡]+|n\.?\s*del\s*[tea]\.?[:.\s]|nota\s+del\s+(?:traductor|editor|autor)|\d{1,3}[.)]\s+(?:n\.?\s*del|nota|en\s+el\s+original|v[ée]ase|del\s+(?:ingl[ée]s|franc[ée]s|lat[íi]n)))""", RegexOption.IGNORE_CASE)
    private val inlineFnRe = Regex("""(?:\[\d{1,3}\]|\(\d{1,3}\)|[¹²³⁴⁵⁶⁷⁸⁹⁰]+|[†‡]+)""")
    private val htmlTagRe = Regex("""<[^>]+>""")

    fun loadBooks(context: Context): MutableList<BookItem> {
        val prefs = context.getSharedPreferences("leora_audiobooks_prefs", Context.MODE_PRIVATE)
        val raw = prefs.getString("books_json", null)
        val type = object : TypeToken<MutableList<BookItem>>() {}.type
        val list = raw?.let { runCatching { Gson().fromJson<MutableList<BookItem>>(it, type) }.getOrNull() }
        // Auto-purge any previously corrupted binary-dumped books (containing replacement chars)
        val clean = list?.filter { b ->
            val sample = b.chapters.firstOrNull()?.paragraphs?.firstOrNull().orEmpty()
            !sample.contains('\uFFFD')
        }?.toMutableList()
        return if (clean.isNullOrEmpty()) mutableListOf(buildShowcaseBook()) else clean
    }

    fun saveBooks(context: Context, books: List<BookItem>) {
        val prefs = context.getSharedPreferences("leora_audiobooks_prefs", Context.MODE_PRIVATE)
        prefs.edit().putString("books_json", Gson().toJson(books.take(25))).apply()
    }

    private fun openStream(ctx: Context, uri: Uri): java.io.InputStream? =
        if (uri.scheme == "file" && uri.path != null) java.io.FileInputStream(uri.path)
        else ctx.contentResolver.openInputStream(uri)

    private fun sniffMagic(ctx: Context, uri: Uri): String = runCatching {
        openStream(ctx, uri)?.use { inp ->
            val hdr = ByteArray(4)
            val n = inp.read(hdr)
            if (n >= 4 && hdr[0] == 0x50.toByte() && hdr[1] == 0x4B.toByte()) "epub"
            else if (n >= 4 && hdr[0] == 0x25.toByte() && hdr[1] == 0x50.toByte() && hdr[2] == 0x44.toByte() && hdr[3] == 0x46.toByte()) "pdf"
            else ""
        }.orEmpty()
    }.getOrDefault("")

    fun importFromUri(context: Context, uri: Uri): BookItem {
        val name = queryName(context, uri).ifBlank { uri.lastPathSegment ?: "Mi Libro" }
        val cleanTitle = name.substringBeforeLast(".").replace('_', ' ').replace('-', ' ').trim()
        val lower = name.lowercase()
        val magic = sniffMagic(context, uri)
        val rawText = when {
            magic == "epub" || lower.endsWith(".epub") -> readEpubText(context, uri)
            magic == "pdf" || lower.endsWith(".pdf") -> readBasicPdfText(context, uri)
            else -> readPlainText(context, uri)
        }
        val chapters = splitIntoChapters(rawText, cleanTitle)
        return BookItem(
            id = "uri_${System.currentTimeMillis()}",
            title = cleanTitle.ifBlank { "Audiolibro" },
            author = "Biblioteca Personal",
            chapters = chapters
        )
    }

    private fun readPlainText(ctx: Context, uri: Uri): String = runCatching {
        openStream(ctx, uri)?.use { inp ->
            BufferedReader(InputStreamReader(inp, Charsets.UTF_8)).readText()
        }.orEmpty()
    }.getOrDefault("")

    private fun readEpubText(ctx: Context, uri: Uri): String = runCatching {
        val entries = mutableListOf<Pair<String, String>>()
        val stream = if (uri.scheme == "file" && uri.path != null) {
            java.io.FileInputStream(uri.path)
        } else {
            ctx.contentResolver.openInputStream(uri)
        }
        stream?.use { inp ->
            ZipInputStream(inp).use { zis ->
                var entry = zis.nextEntry
                while (entry != null) {
                    val n = entry.name.lowercase()
                    val isDoc = n.endsWith(".xhtml") || n.endsWith(".html") || n.endsWith(".htm") || n.endsWith(".xml")
                    val skip = n.startsWith("meta-inf/") || n.contains("nav") || n.contains("toc") || n.contains("portada") || n.contains("cover") || n.endsWith("container.xml")
                    if (!entry.isDirectory && isDoc && !skip) {
                        val bytes = zis.readBytes()
                        val txt = stripHtml(String(bytes, Charsets.UTF_8))
                        if (txt.length > 40) entries.add(entry.name to txt)
                    }
                    zis.closeEntry()
                    entry = zis.nextEntry
                }
            }
        }
        entries.sortedBy { it.first }.joinToString("\n\n") { it.second }
    }.getOrDefault("")

    private fun readBasicPdfText(ctx: Context, uri: Uri): String = runCatching {
        val bytes = openStream(ctx, uri)?.use { it.readBytes() } ?: return@runCatching ""
        val raw = String(bytes, Charsets.ISO_8859_1)
        val matches = Regex("""\(([^()]{4,240})\)""").findAll(raw)
        val cleaned = matches.map { it.groupValues[1].replace("\\n", " ").replace("\\r", " ") }
            .filter { s -> s.count { it.isLetter() } >= 3 }
            .take(1500)
            .joinToString("\n")
        cleaned.ifBlank { "Este PDF usa compresión avanzada. Exporta como EPUB o TXT para lectura dramatizada completa." }
    }.getOrDefault("")

    private fun stripHtml(src: String): String {
        val pre = src
            .replace(Regex("""<(script|style|head|header|footer|nav|aside)[^>]*>.*?</\1>""", setOf(RegexOption.DOT_MATCHES_ALL, RegexOption.IGNORE_CASE)), " ")
            .replace(Regex("""<sup[^>]*>\s*[\[\(]?\d{1,3}[\]\)]?\s*</sup>""", RegexOption.IGNORE_CASE), "")
            .replace(Regex("""<(p|br|div|h[1-6]|li)[^>]*>""", RegexOption.IGNORE_CASE), "\n")
            .replace(htmlTagRe, "")
        return android.text.Html.fromHtml(pre, android.text.Html.FROM_HTML_MODE_LEGACY).toString()
            .replace('\u00A0', ' ')
    }

    private fun normHeaderKey(s: String): String =
        s.replace(Regex("\\d+"), "").trim(' ', '-', '—', '–', '·', '•', '|', ':', ',', '.').replace(Regex("\\s+"), " ").lowercase()

    private fun splitIntoChapters(raw: String, fallbackTitle: String): List<ChapterItem> {
        val lines = raw.replace("\r\n", "\n").split("\n")
        val titleKey = normHeaderKey(fallbackTitle)
        val headerCounts = HashMap<String, Int>()
        for (ln in lines) {
            val s = ln.trim()
            if (s.isEmpty() || s.length > 88 || s.startsWith("—") || s.startsWith("–") || s.startsWith("«") || chapterRe.matches(s)) continue
            val k = normHeaderKey(s)
            if (k.length >= 3) headerCounts[k] = (headerCounts[k] ?: 0) + 1
        }
        val repeatedHeaders = headerCounts.filterValues { it >= 3 }.keys.toMutableSet()
        if (titleKey.length >= 4) repeatedHeaders.add(titleKey)

        val out = mutableListOf<ChapterItem>()
        var curTitle = "Capítulo 1"
        val curParas = mutableListOf<String>()
        val buf = StringBuilder()

        fun flushPara() {
            val t = inlineFnRe.replace(buf.toString(), "").replace(Regex("""\s{2,}"""), " ").trim()
            buf.setLength(0)
            if (t.length < 4 || boilerplateRe.containsMatchIn(t) || footnoteParaRe.containsMatchIn(t)) return
            curParas.add(t)
        }

        fun flushChap() {
            flushPara()
            if (curParas.isNotEmpty()) {
                out.add(ChapterItem(curTitle, curParas.toList()))
                curParas.clear()
            }
        }

        for (ln in lines) {
            val s = ln.trim()
            if (s.isEmpty()) {
                flushPara()
                continue
            }
            if (pageNumRe.matches(s) || boilerplateRe.containsMatchIn(s) || footnoteParaRe.containsMatchIn(s)) {
                flushPara()
                continue
            }
            if (s.length <= 88 && !s.startsWith("—") && !s.startsWith("–") && !chapterRe.matches(s) && normHeaderKey(s) in repeatedHeaders) {
                flushPara()
                continue
            }
            if (s.length <= 80 && chapterRe.matches(s)) {
                flushChap()
                curTitle = s
                continue
            }
            if (buf.isNotEmpty()) buf.append(' ')
            buf.append(s)
        }
        flushChap()

        if (out.isEmpty()) return listOf(ChapterItem(fallbackTitle, listOf("Sin texto legible en este archivo.")))
        if (out.size == 1 && out[0].paragraphs.size > 45) {
            return out[0].paragraphs.chunked(32).mapIndexed { i, chunk -> ChapterItem("Parte ${i + 1}", chunk) }
        }
        return out.take(60)
    }

    private fun queryName(ctx: Context, uri: Uri): String {
        if (uri.scheme == "file") return uri.lastPathSegment.orEmpty()
        return runCatching {
            ctx.contentResolver.query(uri, null, null, null, null)?.use { c ->
                val col = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (col >= 0 && c.moveToFirst()) c.getString(col) else ""
            }.orEmpty()
        }.getOrDefault("")
    }

    fun buildShowcaseBook(): BookItem = BookItem(
        id = "builtin_flores",
        title = "El Guardián de la Puerta de las Flores",
        author = "LeoraOS Originals · Multi-Voz",
        chapters = listOf(
            ChapterItem(
                "Cap. 1 · Lluvia en la Biblioteca",
                listOf(
                    "La lluvia golpeaba suavemente los altos ventanales de la vieja biblioteca mientras el fuego de la chimenea iluminaba los lomos dorados.",
                    "—¿Escuchaste ese sonido en el corredor? —preguntó Elena acercando la lámpara al mapa antiguo.",
                    "—No es el viento —respondió Mateo con voz serena—. Cada medianoche, los libros vuelven a recordar a quienes los escribieron.",
                    "Afuera, un trueno lejano recorrió los tejados de piedra y el aroma de la madera húmeda llenó la sala.",
                    "—Entonces escuchemos juntos la primera página —dijo Elena sonriendo—. Esta historia merece cobrar vida."
                )
            ),
            ChapterItem(
                "Cap. 2 · El Mapa de las Estrellas",
                listOf(
                    "Sobre la mesa de roble se desplegó una carta náutica trazada en tinta azul y polvo de oro.",
                    "—Esta ruta une el Mediterráneo con las montañas de los Andes —explicó el maestro Tomás señalando la brújula.",
                    "—Nadie ha cruzado ese camino desde hace un siglo —susurró Sofía maravillada—. ¿De verdad sigue en pie el puente de cristal?",
                    "El viento de la madrugada sopló entre las columnas de la catedral mientras las campanas anunciaban el amanecer."
                )
            )
        )
    )
}
