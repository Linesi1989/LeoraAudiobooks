package com.leoos.leoraaudiobooks.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.core.view.WindowCompat
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.leoos.leoraaudiobooks.R
import com.leoos.leoraaudiobooks.data.BookParser
import com.leoos.leoraaudiobooks.data.CastEngine
import com.leoos.leoraaudiobooks.data.DriveLibraryCatalog
import com.leoos.leoraaudiobooks.model.BookItem
import com.leoos.leoraaudiobooks.model.CharacterCast
import com.leoos.leoraaudiobooks.model.DramaticSegment
import com.leoos.leoraaudiobooks.player.AudiobookEngine
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

class MainActivity : AppCompatActivity() {

    private val uiScope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private lateinit var rootView: View
    private lateinit var titleTxt: TextView
    private lateinit var moodBadge: TextView
    private lateinit var speakerNow: TextView
    private lateinit var progressTxt: TextView
    private lateinit var btnPlay: TextView
    private lateinit var btnPaper: TextView
    private lateinit var btnSpeed: TextView
    private lateinit var btnAmb: TextView
    private lateinit var btnVoicePitch: TextView
    private lateinit var btnCast: TextView
    private lateinit var btnSleep: TextView
    private lateinit var segRecycler: RecyclerView

    private var books: MutableList<BookItem> = mutableListOf()
    private var curBookIdx = 0
    private var curChapIdx = 0
    private var curCast: List<CharacterCast> = emptyList()
    private val castOverrides = mutableMapOf<String, CharacterCast>()

    private var paperIdx = 0
    private var speedIdx = 1
    private val speeds = listOf(0.85f, 1.0f, 1.15f, 1.3f, 1.5f)
    private var sleepIdx = 0
    private val sleepOpts = listOf(0, 15, 30, 60)

    private lateinit var bookAdapter: ChipAdapter
    private lateinit var chapAdapter: ChipAdapter
    private lateinit var segAdapter: SegmentAdapter

    private val openDocLauncher = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@registerForActivityResult
        runCatching { contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION) }
        Toast.makeText(this, "Procesando libro, reparto y efectos SFX…", Toast.LENGTH_SHORT).show()
        uiScope.launch(Dispatchers.IO) {
            val imported = BookParser.importFromUri(this@MainActivity, uri)
            books.add(0, imported)
            BookParser.saveBooks(this@MainActivity, books)
            launch(Dispatchers.Main) {
                selectBook(0)
                Toast.makeText(this@MainActivity, "✓ «${imported.title}» listo", Toast.LENGTH_SHORT).show()
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        setContentView(R.layout.activity_main)

        AudiobookEngine.init(this)
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 902)
        }

        rootView = findViewById(R.id.abRoot)
        titleTxt = findViewById(R.id.abBookTitle)
        moodBadge = findViewById(R.id.abMoodBadge)
        speakerNow = findViewById(R.id.abSpeakerNow)
        progressTxt = findViewById(R.id.abProgressTxt)
        btnPlay = findViewById(R.id.btnAbPlay)
        btnPaper = findViewById(R.id.btnPaperTheme)
        btnSpeed = findViewById(R.id.btnSpeed)
        btnAmb = findViewById(R.id.btnAmbience)
        btnVoicePitch = findViewById(R.id.btnVoicePitch)
        btnCast = findViewById(R.id.btnCastStudio)
        btnSleep = findViewById(R.id.btnSleep)
        segRecycler = findViewById(R.id.abSegmentsRecycler)

        bookAdapter = ChipAdapter { selectBook(it) }
        chapAdapter = ChipAdapter { selectChapter(it) }
        segAdapter = SegmentAdapter { idx -> AudiobookEngine.playFrom(idx) }

        findViewById<RecyclerView>(R.id.abBooksRecycler).apply {
            layoutManager = LinearLayoutManager(this@MainActivity, LinearLayoutManager.HORIZONTAL, false)
            adapter = bookAdapter
        }
        findViewById<RecyclerView>(R.id.abChaptersRecycler).apply {
            layoutManager = LinearLayoutManager(this@MainActivity, LinearLayoutManager.HORIZONTAL, false)
            adapter = chapAdapter
        }
        segRecycler.layoutManager = LinearLayoutManager(this)
        segRecycler.adapter = segAdapter

        findViewById<View>(R.id.btnOpenBook).setOnClickListener {
            openDocLauncher.launch(arrayOf("application/epub+zip", "text/plain", "application/pdf", "*/*"))
        }
        btnPlay.setOnClickListener { AudiobookEngine.togglePlayPause() }
        findViewById<View>(R.id.btnAbPrev).setOnClickListener { AudiobookEngine.previous() }
        findViewById<View>(R.id.btnAbNext).setOnClickListener { AudiobookEngine.next() }

        val openDriveCatalog = {
            StudioDialogs.showDriveCatalog(this) { entry ->
                Toast.makeText(this, "Descargando «${entry.title}» de la Biblioteca…", Toast.LENGTH_SHORT).show()
                uiScope.launch {
                    runCatching { DriveLibraryCatalog.downloadAndParse(this@MainActivity, entry) }
                        .onSuccess { book ->
                            books.removeAll { it.id == book.id }
                            books.add(0, book)
                            BookParser.saveBooks(this@MainActivity, books)
                            selectBook(0)
                            Toast.makeText(this@MainActivity, "«${book.title}» listo con reparto multi-voz", Toast.LENGTH_SHORT).show()
                        }
                        .onFailure { err ->
                            Toast.makeText(this@MainActivity, "Error: ${err.message}", Toast.LENGTH_LONG).show()
                        }
                }
            }
        }
        findViewById<View>(R.id.btnDriveCatalog).setOnClickListener { openDriveCatalog() }
        findViewById<View>(R.id.btnHeaderLibrary).setOnClickListener { openDriveCatalog() }
        btnVoicePitch.setOnClickListener {
            StudioDialogs.showVoiceAndPitchDialog(this) { rebuildCurrentChapter(keepIndex = true) }
        }
        AudiobookEngine.setOnVoicesReadyListener { count ->
            btnVoicePitch.text = if (count > 0) "Voces ($count)" else "Voz y Tono"
            if (books.isNotEmpty() && count > 0) {
                rebuildCurrentChapter(keepIndex = true)
            }
        }
        findViewById<View>(R.id.btnSoundGallery).setOnClickListener {
            StudioDialogs.showSoundGallery(this) {}
        }
        btnCast.setOnClickListener {
            StudioDialogs.showCastDialog(this, curCast) { updated ->
                castOverrides[updated.name] = updated
                rebuildCurrentChapter(keepIndex = true)
            }
        }

        btnPaper.setOnClickListener {
            paperIdx = (paperIdx + 1) % 3
            applyPaperTheme()
        }
        btnSpeed.setOnClickListener {
            speedIdx = (speedIdx + 1) % speeds.size
            val sp = speeds[speedIdx]
            btnSpeed.text = "${sp}×"
            AudiobookEngine.setSpeed(sp)
        }
        btnAmb.setOnClickListener {
            val on = AudiobookEngine.toggleAmbience()
            btnAmb.text = if (on) "Música ON" else "Música OFF"
        }
        btnSleep.setOnClickListener {
            sleepIdx = (sleepIdx + 1) % sleepOpts.size
            val m = sleepOpts[sleepIdx]
            btnSleep.text = if (m == 0) "Off" else "${m}m"
            AudiobookEngine.setSleepMinutes(m)
        }

        books = BookParser.loadBooks(this)
        selectBook(0)

        uiScope.launch {
            AudiobookEngine.state.collectLatest { st ->
                btnPlay.text = if (st.isPlaying) "❚❚" else "▶"
                speakerNow.text = st.speaker
                moodBadge.text = "${st.moodLabel} · ${st.lastSfxLabel}"
                progressTxt.text = "Línea ${st.segmentIndex + 1}/${st.totalSegments.coerceAtLeast(1)} · ${st.chapterTitle}"
                if (segAdapter.setActive(st.segmentIndex) && st.isPlaying) {
                    segRecycler.smoothScrollToPosition(st.segmentIndex)
                }
            }
        }
    }

    override fun onResume() {
        super.onResume()
        AudiobookEngine.refreshVoices()
    }

    override fun onDestroy() {
        AudiobookEngine.setOnVoicesReadyListener(null)
        uiScope.cancel()
        super.onDestroy()
    }

    private fun selectBook(idx: Int) {
        if (idx !in books.indices) return
        curBookIdx = idx
        val b = books[idx]
        titleTxt.text = b.title
        bookAdapter.submit(books.map { it.title }, curBookIdx)
        selectChapter(0)
    }

    private fun selectChapter(cIdx: Int) {
        val b = books.getOrNull(curBookIdx) ?: return
        if (cIdx !in b.chapters.indices) return
        curChapIdx = cIdx
        chapAdapter.submit(b.chapters.map { it.title }, curChapIdx)
        rebuildCurrentChapter(keepIndex = false)
    }

    private fun rebuildCurrentChapter(keepIndex: Boolean) {
        val b = books.getOrNull(curBookIdx) ?: return
        val ch = b.chapters.getOrNull(curChapIdx) ?: return
        val startIdx = if (keepIndex) AudiobookEngine.state.value.segmentIndex else 0
        progressTxt.text = "Analizando libro, perspectiva y personajes…"
        uiScope.launch(Dispatchers.Default) {
            val res = CastEngine.analyzeBookChapter(
                b.chapters,
                curChapIdx,
                availableVoices = AudiobookEngine.getSpanishVoiceNames(),
                maleVoices = AudiobookEngine.getMaleVoiceNames(),
                femaleVoices = AudiobookEngine.getFemaleVoiceNames(),
                narratorVoice = AudiobookEngine.getNarratorVoice(),
                overrides = castOverrides
            )
            launch(Dispatchers.Main) {
                curCast = res.cast
                btnCast.text = "Reparto (${res.cast.size})"
                segAdapter.submit(res.segments)
                AudiobookEngine.loadChapter(b.title, ch.title, res.segments, startIdx, keepPlaying = keepIndex)
                if (!keepIndex) {
                    Toast.makeText(this@MainActivity, res.povSummary, Toast.LENGTH_SHORT).show()
                }
            }
        }
    }

    private fun applyPaperTheme() {
        val (bg, txt, lbl) = when (paperIdx) {
            1 -> Triple(0xFF1F1912.toInt(), 0xFFF5EBD6.toInt(), "Sepia")
            2 -> Triple(0xFFF3F4F6.toInt(), 0xFF111827.toInt(), "Día")
            else -> Triple(0xFF000000.toInt(), 0xFFFFFFFF.toInt(), "Noche")
        }
        rootView.setBackgroundColor(bg)
        titleTxt.setTextColor(txt)
        btnPaper.text = lbl
        segAdapter.setTextColor(txt)
    }

    private class ChipAdapter(private val onPick: (Int) -> Unit) : RecyclerView.Adapter<ChipAdapter.VH>() {
        private var labels: List<String> = emptyList()
        private var sel = 0
        fun submit(list: List<String>, active: Int) { labels = list; sel = active; notifyDataSetChanged() }
        class VH(v: View) : RecyclerView.ViewHolder(v) { val tv: TextView = v.findViewById(R.id.chipTxt) }
        override fun onCreateViewHolder(p: ViewGroup, t: Int) = VH(LayoutInflater.from(p.context).inflate(R.layout.item_chip, p, false))
        override fun getItemCount() = labels.size
        override fun onBindViewHolder(h: VH, pos: Int) {
            val act = pos == sel
            h.tv.text = labels[pos]
            h.tv.setBackgroundResource(if (act) R.drawable.bg_amber_pill else R.drawable.bg_glass_pill)
            h.tv.setTextColor(if (act) Color.BLACK else Color.WHITE)
            h.tv.setOnClickListener { onPick(pos) }
        }
    }

    private class SegmentAdapter(private val onTap: (Int) -> Unit) : RecyclerView.Adapter<SegmentAdapter.VH>() {
        private var items: List<DramaticSegment> = emptyList()
        private var activeIdx = 0
        private var textColor = Color.WHITE
        fun submit(list: List<DramaticSegment>) { items = list; activeIdx = 0; notifyDataSetChanged() }
        fun setTextColor(col: Int) { textColor = col; notifyDataSetChanged() }
        fun setActive(idx: Int): Boolean {
            if (idx == activeIdx) return false
            val old = activeIdx; activeIdx = idx
            if (old in items.indices) notifyItemChanged(old)
            if (idx in items.indices) notifyItemChanged(idx)
            return true
        }
        class VH(v: View) : RecyclerView.ViewHolder(v) {
            val box: View = v.findViewById(R.id.segBox)
            val spk: TextView = v.findViewById(R.id.segSpeaker)
            val txt: TextView = v.findViewById(R.id.segText)
        }
        override fun onCreateViewHolder(p: ViewGroup, t: Int) = VH(LayoutInflater.from(p.context).inflate(R.layout.item_segment, p, false))
        override fun getItemCount() = items.size
        override fun onBindViewHolder(h: VH, pos: Int) {
            val s = items[pos]
            val act = pos == activeIdx
            val d = h.box.resources.displayMetrics.density
            val sfxBadge = if (s.sfxLabel.isNotBlank()) "  ·  ${s.sfxLabel}" else ""
            h.spk.text = "${s.speaker.uppercase()}$sfxBadge"
            h.spk.setTextColor(s.colorInt)
            h.txt.text = s.text
            h.txt.setTextColor(textColor)
            h.txt.alpha = if (act) 1.0f else 0.78f
            h.box.background = GradientDrawable().apply {
                setColor(if (act) 0x2DF59E0B else 0x12FFFFFF)
                cornerRadius = 16f * d
                if (act) setStroke((1.5f * d).toInt(), s.colorInt)
            }
            h.box.setOnClickListener { onTap(pos) }
        }
    }
}
