package com.leoos.leoraaudiobooks.player

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.support.v4.media.MediaMetadataCompat
import android.support.v4.media.session.MediaSessionCompat
import android.support.v4.media.session.PlaybackStateCompat
import androidx.core.app.NotificationCompat
import androidx.media.app.NotificationCompat.MediaStyle
import com.leoos.leoraaudiobooks.R
import com.leoos.leoraaudiobooks.ui.MainActivity

class AudiobookService : Service() {
    companion object {
        const val CHANNEL_ID = "leora_audiobooks_playback"
        const val NOTIF_ID = 7801
        const val ACTION_SYNC = "com.leoos.leoraaudiobooks.SYNC"
        const val ACTION_PREV = "com.leoos.leoraaudiobooks.PREV"
        const val ACTION_TOGGLE = "com.leoos.leoraaudiobooks.TOGGLE"
        const val ACTION_NEXT = "com.leoos.leoraaudiobooks.NEXT"
    }

    private lateinit var session: MediaSessionCompat
    private var wakeLock: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        AudiobookEngine.init(this)
        ensureChannel()
        session = MediaSessionCompat(this, "LeoraAudiobooksSession").apply {
            setCallback(object : MediaSessionCompat.Callback() {
                override fun onPlay() { if (!AudiobookEngine.state.value.isPlaying) AudiobookEngine.togglePlayPause() }
                override fun onPause() { if (AudiobookEngine.state.value.isPlaying) AudiobookEngine.togglePlayPause() }
                override fun onSkipToNext() { AudiobookEngine.next() }
                override fun onSkipToPrevious() { AudiobookEngine.previous() }
            })
            isActive = true
        }
        val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
        wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "LeoraAudiobooks::WakeLock").apply {
            setReferenceCounted(false)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_PREV -> AudiobookEngine.previous()
            ACTION_TOGGLE -> AudiobookEngine.togglePlayPause()
            ACTION_NEXT -> AudiobookEngine.next()
        }
        val st = AudiobookEngine.state.value
        updateSession(st.bookTitle, "${st.speaker} · ${st.chapterTitle}", st.isPlaying)
        val notif = buildNotif(st.bookTitle, "${st.speaker} · ${st.moodLabel}", st.isPlaying)
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK)
        } else {
            startForeground(NOTIF_ID, notif)
        }
        runCatching {
            if (st.isPlaying) {
                if (wakeLock?.isHeld == false) wakeLock?.acquire(4 * 60 * 60 * 1000L)
            } else {
                if (wakeLock?.isHeld == true) wakeLock?.release()
            }
        }
        return START_STICKY
    }

    override fun onDestroy() {
        runCatching {
            if (wakeLock?.isHeld == true) wakeLock?.release()
            session.isActive = false
            session.release()
        }
        super.onDestroy()
    }

    private fun updateSession(title: String, sub: String, playing: Boolean) {
        session.setMetadata(
            MediaMetadataCompat.Builder()
                .putString(MediaMetadataCompat.METADATA_KEY_TITLE, title)
                .putString(MediaMetadataCompat.METADATA_KEY_ARTIST, sub)
                .build()
        )
        session.setPlaybackState(
            PlaybackStateCompat.Builder()
                .setActions(
                    PlaybackStateCompat.ACTION_PLAY or PlaybackStateCompat.ACTION_PAUSE or
                        PlaybackStateCompat.ACTION_PLAY_PAUSE or PlaybackStateCompat.ACTION_SKIP_TO_NEXT or
                        PlaybackStateCompat.ACTION_SKIP_TO_PREVIOUS
                )
                .setState(if (playing) PlaybackStateCompat.STATE_PLAYING else PlaybackStateCompat.STATE_PAUSED, 0L, 1f)
                .build()
        )
    }

    private fun buildNotif(title: String, sub: String, playing: Boolean): Notification {
        val openPi = PendingIntent.getActivity(
            this, 0,
            Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_book)
            .setContentTitle(title)
            .setContentText(sub)
            .setContentIntent(openPi)
            .setOngoing(playing)
            .setOnlyAlertOnce(true)
            .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
            .addAction(android.R.drawable.ic_media_previous, "Anterior", pi(1, ACTION_PREV))
            .addAction(if (playing) android.R.drawable.ic_media_pause else android.R.drawable.ic_media_play, if (playing) "Pausar" else "Escuchar", pi(2, ACTION_TOGGLE))
            .addAction(android.R.drawable.ic_media_next, "Siguiente", pi(3, ACTION_NEXT))
            .setStyle(MediaStyle().setMediaSession(session.sessionToken).setShowActionsInCompactView(0, 1, 2))
            .build()
    }

    private fun pi(code: Int, act: String): PendingIntent =
        PendingIntent.getService(
            this, code, Intent(this, AudiobookService::class.java).apply { action = act },
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

    private fun ensureChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            val nm = getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "Leora Audiobooks", NotificationManager.IMPORTANCE_LOW).apply {
                    setShowBadge(false)
                    lockscreenVisibility = Notification.VISIBILITY_PUBLIC
                }
            )
        }
    }
}
