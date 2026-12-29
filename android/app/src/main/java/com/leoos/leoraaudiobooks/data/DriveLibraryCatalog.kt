package com.leoos.leoraaudiobooks.data

import android.content.Context
import android.net.Uri
import com.leoos.leoraaudiobooks.model.BookItem
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

data class DriveCatalogEntry(
    val id: String,
    val title: String,
    val author: String,
    val series: String,
    val ext: String,
    val letter: String
)

object DriveLibraryCatalog {

    private const val UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/126.0 Mobile Safari/537.36"
    private var cachedList: List<DriveCatalogEntry>? = null

    fun loadCatalog(ctx: Context): List<DriveCatalogEntry> {
        cachedList?.let { return it }
        val raw = runCatching {
            ctx.assets.open("drive_catalog.json").bufferedReader().use { it.readText() }
        }.getOrDefault("")
        if (raw.isBlank()) return emptyList()
        val arr = runCatching { JSONObject(raw).optJSONArray("books") }.getOrNull() ?: return emptyList()
        val list = ArrayList<DriveCatalogEntry>(arr.length())
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            val id = o.optString("id").trim()
            if (id.isBlank()) continue
            list.add(
                DriveCatalogEntry(
                    id = id,
                    title = o.optString("title").ifBlank { o.optString("fileName", "Libro") },
                    author = o.optString("author"),
                    series = o.optString("series"),
                    ext = o.optString("ext", "epub").lowercase(),
                    letter = o.optString("letter", "").uppercase()
                )
            )
        }
        cachedList = list
        return list
    }

    fun isCached(ctx: Context, entry: DriveCatalogEntry): Boolean {
        val f = vaultFile(ctx, entry)
        return f.isFile && f.length() > 1024L
    }

    private fun vaultFile(ctx: Context, entry: DriveCatalogEntry): File {
        val dir = File(ctx.filesDir, "drive_vault").apply { mkdirs() }
        val safeId = entry.id.replace(Regex("[^a-zA-Z0-9_-]"), "")
        val ext = entry.ext.replace(Regex("[^a-z0-9]"), "").ifBlank { "epub" }
        return File(dir, "$safeId.$ext")
    }

    suspend fun downloadAndParse(ctx: Context, entry: DriveCatalogEntry): BookItem = withContext(Dispatchers.IO) {
        val target = vaultFile(ctx, entry)
        if (!target.isFile || target.length() <= 1024L) {
            val encId = URLEncoder.encode(entry.id, "UTF-8")
            val urls = listOf(
                "https://drive.usercontent.google.com/download?id=$encId&export=download&confirm=t",
                "https://drive.google.com/uc?export=download&id=$encId&confirm=t"
            )
            var bytes: ByteArray? = null
            for (u in urls) {
                val res = fetchBytes(u) ?: continue
                val head = String(res.take(320).toByteArray(), Charsets.UTF_8).lowercase()
                if (head.contains("<html") || head.contains("<!doctype")) {
                    val m = Regex("""name="uuid"\s+value="([^"]+)"""").find(String(res, Charsets.UTF_8))
                    if (m != null) {
                        val confirmUrl = "https://drive.usercontent.google.com/download?id=$encId&export=download&confirm=t&uuid=${URLEncoder.encode(m.groupValues[1], "UTF-8")}"
                        val res2 = fetchBytes(confirmUrl)
                        if (res2 != null && res2.size > 1024) {
                            bytes = res2; break
                        }
                    }
                    continue
                }
                if (res.size > 1024) {
                    bytes = res; break
                }
            }
            val finalBytes = bytes ?: throw IllegalStateException("No se pudo descargar desde Google Drive.")
            target.writeBytes(finalBytes)
        }
        val parsed = BookParser.importFromUri(ctx, Uri.fromFile(target))
        parsed.copy(
            id = "drive:${entry.id}",
            title = entry.title.ifBlank { parsed.title },
            author = entry.author.ifBlank { parsed.author }
        )
    }

    private fun fetchBytes(urlStr: String): ByteArray? = runCatching {
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            instanceFollowRedirects = true
            connectTimeout = 15000
            readTimeout = 25000
            setRequestProperty("User-Agent", UA)
        }
        try {
            if (conn.responseCode in 200..299) conn.inputStream.use { it.readBytes() } else null
        } finally {
            conn.disconnect()
        }
    }.getOrNull()
}
