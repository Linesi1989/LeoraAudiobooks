package com.leoos.leoraaudiobooks.ui

import android.app.AlertDialog
import android.content.Context
import android.graphics.Color
import android.text.Editable
import android.text.TextWatcher
import android.view.Gravity
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.ArrayAdapter
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.TextView
import com.leoos.leoraaudiobooks.data.DriveCatalogEntry
import com.leoos.leoraaudiobooks.data.DriveLibraryCatalog
import com.leoos.leoraaudiobooks.data.StudioSoundCatalog
import com.leoos.leoraaudiobooks.model.CharacterCast
import com.leoos.leoraaudiobooks.player.AudiobookEngine

object StudioDialogs {

    fun showSoundGallery(ctx: Context, onChanged: () -> Unit) {
        val root = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(36, 28, 36, 24)
            setBackgroundColor(0xFF101522.toInt())
        }

        val chkSfx = CheckBox(ctx).apply {
            text = "Auto-SFX en el texto (puertas, lluvia, truenos, latidos…)"
            setTextColor(Color.WHITE)
            isChecked = AudiobookEngine.isSfxOn()
            setOnCheckedChangeListener { _, v ->
                AudiobookEngine.setSfxOn(v)
                onChanged()
            }
        }
        root.addView(chkSfx)

        val ambLbl = label(ctx, "Volumen Música Ambiental: ${AudiobookEngine.getAmbVolumePercent()}%", 0xFFFBBF24.toInt())
        root.addView(ambLbl)
        root.addView(SeekBar(ctx).apply {
            max = 90
            progress = AudiobookEngine.getAmbVolumePercent()
            setOnSeekBarChangeListener(simpleSeek { p ->
                ambLbl.text = "Volumen Música Ambiental: $p%"
                AudiobookEngine.setAmbVolumePercent(p)
            })
        })

        val sfxLbl = label(ctx, "Volumen Efectos SFX: ${AudiobookEngine.getSfxVolumePercent()}%", 0xFF38BDF8.toInt())
        root.addView(sfxLbl)
        root.addView(SeekBar(ctx).apply {
            max = 100
            progress = AudiobookEngine.getSfxVolumePercent()
            setOnSeekBarChangeListener(simpleSeek { p ->
                sfxLbl.text = "Volumen Efectos SFX: $p%"
                AudiobookEngine.setSfxVolumePercent(p)
            })
        })

        root.addView(label(ctx, "\n12 Ambientes Musicales (Toca para fijar o Automático)", 0xFFFBBF24.toInt()))
        val moodItems = listOf("auto" to "Automático por Escena (IA)") + StudioSoundCatalog.AMBIENCES.map { it.id to it.label }
        moodItems.chunked(2).forEach { pair ->
            val row = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
            pair.forEach { (id, lbl) ->
                val active = AudiobookEngine.getManualMood() == id
                val btn = pillBtn(ctx, lbl, active) {
                    AudiobookEngine.setManualMood(id, previewNow = true)
                    onChanged()
                }
                row.addView(btn)
            }
            root.addView(row)
        }

        root.addView(label(ctx, "\nMesa de 12 Efectos Sonoros (Toca para disparar en vivo)", 0xFF38BDF8.toInt()))
        StudioSoundCatalog.SFX_LIST.chunked(2).forEach { pair ->
            val row = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
            pair.forEach { entry ->
                row.addView(pillBtn(ctx, entry.label, false) {
                    AudiobookEngine.playSfx(entry.id)
                })
            }
            root.addView(row)
        }

        val scroll = ScrollView(ctx).apply { addView(root) }
        AlertDialog.Builder(ctx)
            .setTitle("Fondos Musicales y 12 SFX")
            .setView(scroll)
            .setPositiveButton("Listo", null)
            .show()
    }

    fun showVoiceAndPitchDialog(ctx: Context, onChanged: () -> Unit) {
        val root = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(36, 28, 36, 24)
            setBackgroundColor(0xFF101522.toInt())
        }

        val curOffset = ((AudiobookEngine.getPitchOffset() + 0.35f) * 100f / 0.70f).toInt().coerceIn(0, 100)
        val pitchLbl = label(ctx, "Tono Global: ${String.format("%+.2f", AudiobookEngine.getPitchOffset())}", 0xFFFBBF24.toInt())
        root.addView(pitchLbl)
        root.addView(SeekBar(ctx).apply {
            max = 100
            progress = curOffset
            setOnSeekBarChangeListener(simpleSeek { p ->
                val delta = (p / 100f) * 0.70f - 0.35f
                pitchLbl.text = "Tono Global: ${String.format("%+.2f", delta)}"
                AudiobookEngine.setPitchOffset(delta)
            })
        })

        val voices = AudiobookEngine.getSpanishVoices()
        val engines = AudiobookEngine.getInstalledEngines()
        val activeEngine = AudiobookEngine.getActiveEngine()

        // 1. Built-in Studio Timbre Presets (instant distinct vocal style even on 1-voice devices!)
        root.addView(label(ctx, "Perfiles de Voz de Estudio:", 0xFFFBBF24.toInt()))
        com.leoos.leoraaudiobooks.player.VoiceCatalogHelper.TIMBRE_PRESETS.chunked(2).forEach { pair ->
            val row = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
            pair.forEach { preset ->
                val isSel = kotlin.math.abs(AudiobookEngine.getPitchOffset() - preset.pitchDelta) < 0.03f
                row.addView(pillBtn(ctx, preset.label, isSel) {
                    AudiobookEngine.applyTimbrePreset(preset)
                    onChanged()
                })
            }
            root.addView(row)
        }

        // 2. TTS Engine Switcher (Google TTS has 12-20+ Spanish voices vs 1 on OEM engines!)
        if (engines.size > 1) {
            root.addView(label(ctx, "\nMotor de Voz Android (recomendado: Google):", 0xFF34D399.toInt()))
            val engRow = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
            engines.take(3).forEach { (pkg, lbl) ->
                val shortLbl = when {
                    pkg.contains("google", true) -> "Google TTS"
                    pkg.contains("samsung", true) -> "Samsung TTS"
                    else -> lbl.take(14)
                }
                engRow.addView(pillBtn(ctx, shortLbl, activeEngine == pkg) {
                    AudiobookEngine.switchEngine(pkg)
                    onChanged()
                })
            }
            root.addView(engRow)
        }

        // 3. Full List of Spanish Voices (Local + HD Network)
        root.addView(label(ctx, "\nVoces en Español disponibles (${voices.size}):", 0xFF38BDF8.toInt()))
        if (voices.isEmpty()) {
            root.addView(label(ctx, "No se detectaron paquetes de voz en Español. Pulsa el botón inferior para instalar voces de Google.", Color.LTGRAY))
        } else {
            voices.forEach { (vName, vLabel) ->
                val isSel = AudiobookEngine.getNarratorVoice() == vName
                val btn = Button(ctx).apply {
                    text = if (isSel) "✓  $vLabel" else vLabel
                    isAllCaps = false
                    textSize = 12f
                    gravity = Gravity.START or Gravity.CENTER_VERTICAL
                    setPadding(24, 16, 24, 16)
                    setTextColor(if (isSel) Color.BLACK else Color.WHITE)
                    setBackgroundColor(if (isSel) 0xFFF59E0B.toInt() else 0xFF1E293B.toInt())
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply { setMargins(0, 6, 0, 6) }
                    setOnClickListener {
                        AudiobookEngine.setNarratorVoice(vName)
                        AudiobookEngine.previewVoice(vName, 1.0f, "Hola, soy tu narrador en Leora Audiobooks.")
                        onChanged()
                    }
                }
                root.addView(btn)
            }
        }

        // 4. Download extra Spanish voice packs button
        val installBtn = Button(ctx).apply {
            text = "Descargar más voces en Español (Google TTS)"
            isAllCaps = false
            textSize = 12.5f
            setTextColor(Color.WHITE)
            setBackgroundColor(0xFF0A84FF.toInt())
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply { setMargins(0, 18, 0, 6) }
            setOnClickListener {
                com.leoos.leoraaudiobooks.player.VoiceCatalogHelper.openInstallVoices(ctx)
            }
        }
        root.addView(installBtn)

        val scroll = ScrollView(ctx).apply { addView(root) }
        AlertDialog.Builder(ctx)
            .setTitle("Voz del Narrador y Tono")
            .setView(scroll)
            .setPositiveButton("Listo", null)
            .show()
    }

    fun showCastDialog(
        ctx: Context,
        cast: List<CharacterCast>,
        onUpdate: (CharacterCast) -> Unit
    ) {
        val voices = AudiobookEngine.getSpanishVoices()
        val pitchPresets = listOf("Grave" to 0.80f, "Normal" to 1.00f, "Cálida" to 1.12f, "Aguda" to 1.24f)
        val root = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(36, 24, 36, 24)
            setBackgroundColor(0xFF101522.toInt())
        }

        cast.forEach { ch ->
            root.addView(label(ctx, "● ${ch.name} (${ch.lines} líneas)", ch.colorInt))
            val row = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
            var curPitch = ch.pitch
            var curVoice = ch.voiceName

            row.addView(pillBtn(ctx, "Tono", false) {
                val nextIdx = (pitchPresets.indexOfFirst { kotlin.math.abs(it.second - curPitch) < 0.08f } + 1) % pitchPresets.size
                curPitch = pitchPresets[nextIdx].second
                val updated = ch.copy(voiceName = curVoice, pitch = curPitch)
                onUpdate(updated)
                AudiobookEngine.previewVoice(curVoice, curPitch, "Soy ${ch.name}, probando tono ${pitchPresets[nextIdx].first}.")
            })

            if (voices.isNotEmpty()) {
                row.addView(pillBtn(ctx, "Cambiar Voz", false) {
                    val idx = (voices.indexOfFirst { it.first == curVoice } + 1) % voices.size
                    curVoice = voices[idx].first
                    val updated = ch.copy(voiceName = curVoice, pitch = curPitch)
                    onUpdate(updated)
                    AudiobookEngine.previewVoice(curVoice, curPitch, "Hola, soy ${ch.name} en este capítulo.")
                })
            }

            row.addView(pillBtn(ctx, "Probar", true) {
                AudiobookEngine.previewVoice(curVoice, curPitch, "Hola, soy ${ch.name}. Así suena mi voz en el libro.")
            })
            root.addView(row)
        }

        val scroll = ScrollView(ctx).apply { addView(root) }
        AlertDialog.Builder(ctx)
            .setTitle("Reparto Dramático (${cast.size} voces)")
            .setView(scroll)
            .setPositiveButton("Aplicar", null)
            .show()
    }

    fun showDriveCatalog(ctx: Context, onPick: (DriveCatalogEntry) -> Unit) {
        val all = DriveLibraryCatalog.loadCatalog(ctx)
        var filtered: List<DriveCatalogEntry> = all.take(200)
        val root = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(28, 22, 28, 18)
            setBackgroundColor(0xFF0C1220.toInt())
        }
        val infoLbl = label(ctx, "${all.size} libros en la Biblioteca Integrada · Toca para descargar", 0xFFFBBF24.toInt())
        root.addView(infoLbl)

        val searchBox = EditText(ctx).apply {
            hint = "Buscar título, autor o saga (Ender, Christie, Poe…)"
            setTextColor(Color.WHITE)
            setHintTextColor(0xFF94A3B8.toInt())
            background = android.graphics.drawable.GradientDrawable().apply {
                cornerRadius = 24f
                setColor(0xFF1A233A.toInt())
                setStroke(2, 0x33FFFFFF)
            }
            setPadding(28, 20, 28, 20)
        }
        root.addView(searchBox)

        val listView = ListView(ctx).apply {
            divider = android.graphics.drawable.ColorDrawable(0x22FFFFFF)
            dividerHeight = 2
            setBackgroundColor(0xFF0C1220.toInt())
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 900).apply {
                topMargin = 14
            }
        }

        val adapter = object : android.widget.BaseAdapter() {
            override fun getCount() = filtered.size
            override fun getItem(pos: Int) = filtered[pos]
            override fun getItemId(pos: Int) = pos.toLong()
            override fun getView(pos: Int, convertView: android.view.View?, parent: android.view.ViewGroup?): android.view.View {
                val e = filtered[pos]
                val cached = DriveLibraryCatalog.isCached(ctx, e)
                val row = LinearLayout(ctx).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    setPadding(16, 20, 16, 20)
                    setBackgroundColor(0xFF121A2D.toInt())
                }
                val textCol = LinearLayout(ctx).apply {
                    orientation = LinearLayout.VERTICAL
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                }
                textCol.addView(TextView(ctx).apply {
                    text = e.title
                    setTextColor(Color.WHITE)
                    textSize = 14f
                    setTypeface(null, android.graphics.Typeface.BOLD)
                })
                val meta = listOf(e.author, e.series).filter { it.isNotBlank() }.joinToString(" · ")
                textCol.addView(TextView(ctx).apply {
                    text = if (meta.isNotBlank()) "$meta (${e.ext.uppercase()})" else e.ext.uppercase()
                    setTextColor(0xFFCBD5E1.toInt())
                    textSize = 11.5f
                    setPadding(0, 4, 0, 0)
                })
                val badge = TextView(ctx).apply {
                    text = if (cached) "Local" else "Descargar"
                    textSize = 11f
                    setTypeface(null, android.graphics.Typeface.BOLD)
                    setTextColor(if (cached) 0xFF052E16.toInt() else Color.WHITE)
                    setPadding(20, 10, 20, 10)
                    background = android.graphics.drawable.GradientDrawable().apply {
                        cornerRadius = 99f
                        setColor(if (cached) 0xFF34D399.toInt() else 0xFF0A84FF.toInt())
                    }
                }
                row.addView(textCol)
                row.addView(badge)
                return row
            }
        }
        listView.adapter = adapter

        fun refresh(q: String) {
            val low = q.trim().lowercase()
            val matches = if (low.isBlank()) all else all.filter {
                "${it.title} ${it.author} ${it.series}".lowercase().contains(low)
            }
            filtered = matches.take(200)
            infoLbl.text = "Mostrando ${filtered.size} de ${matches.size} libros"
            adapter.notifyDataSetChanged()
        }
        refresh("")

        searchBox.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, st: Int, c: Int, a: Int) = Unit
            override fun onTextChanged(s: CharSequence?, st: Int, b: Int, c: Int) = refresh(s?.toString() ?: "")
            override fun afterTextChanged(s: Editable?) = Unit
        })

        root.addView(listView)
        val dlg = AlertDialog.Builder(ctx)
            .setTitle("Biblioteca Integrada (${all.size} libros)")
            .setView(root)
            .setNegativeButton("Cerrar", null)
            .create()

        listView.setOnItemClickListener { _, _, pos, _ ->
            filtered.getOrNull(pos)?.let { picked ->
                dlg.dismiss()
                onPick(picked)
            }
        }
        dlg.show()
    }

    private fun label(ctx: Context, txt: String, col: Int) = TextView(ctx).apply {
        text = txt
        setTextColor(col)
        textSize = 13f
        setPadding(0, 12, 0, 6)
    }

    private fun pillBtn(ctx: Context, txt: String, active: Boolean, onClick: () -> Unit) = Button(ctx).apply {
        text = txt
        isAllCaps = false
        textSize = 11f
        gravity = Gravity.CENTER
        setTextColor(if (active) Color.BLACK else Color.WHITE)
        setBackgroundColor(if (active) 0xFFF59E0B.toInt() else 0xFF1E293B.toInt())
        layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply {
            setMargins(6, 6, 6, 6)
        }
        setOnClickListener { onClick() }
    }

    private fun simpleSeek(onChange: (Int) -> Unit) = object : SeekBar.OnSeekBarChangeListener {
        override fun onProgressChanged(sb: SeekBar?, p: Int, fromUser: Boolean) { if (fromUser) onChange(p) }
        override fun onStartTrackingTouch(sb: SeekBar?) = Unit
        override fun onStopTrackingTouch(sb: SeekBar?) = Unit
    }
}
