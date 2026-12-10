package com.padremote.app.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.media.MediaMetadata
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.Build
import android.os.IBinder
import com.padremote.app.MainActivity
import com.padremote.app.data.SettingsStore
import com.padremote.app.media.NowPlaying
import com.padremote.app.net.ConnState
import com.padremote.app.net.ConnectionHolder
import com.padremote.app.perf.AppVisibility
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.launch

/**
 * Foreground service that keeps the session alive and fast (C-13).
 *
 * Started when the connection becomes Connected and stopped on disconnect. It holds the
 * wake + Wi-Fi locks (PerformanceLocks) in the foreground and in the background or while
 * locked, and survives the Activity, so swiping the app away does not disconnect.
 *
 * M8 reuses this one service for the lock-screen media controls (Section 7.2): when the
 * setting is on and the PC is playing something, the notification becomes a MediaStyle
 * notification with the title, artist, art and play/pause, previous and next actions.
 * Nothing is played on the phone; every action is sent to the PC as a `media` intent.
 *
 * If POST_NOTIFICATIONS was refused the service still runs; the system just hides the
 * notification.
 */
class ConnectionService : Service() {
    private lateinit var locks: PerformanceLocks
    private var pcName: String = "PC"
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    private var mediaSession: MediaSession? = null
    private var collecting = false
    private var latestNow: NowPlaying? = null
    private var latestLock = true
    private var artBytes: ByteArray? = null
    private var artBitmap: Bitmap? = null

    private val visibilityListener = {
        locks.apply(AppVisibility.foreground, AppVisibility.screenOn)
    }

    private val screenReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            when (intent?.action) {
                Intent.ACTION_SCREEN_ON -> AppVisibility.setScreenOn(true)
                Intent.ACTION_SCREEN_OFF -> AppVisibility.setScreenOn(false)
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        locks = PerformanceLocks(this)
        createChannel()
        setupMediaSession()
        AppVisibility.listener = visibilityListener
        val filter = IntentFilter().apply {
            addAction(Intent.ACTION_SCREEN_ON)
            addAction(Intent.ACTION_SCREEN_OFF)
        }
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                registerReceiver(screenReceiver, filter, Context.RECEIVER_NOT_EXPORTED)
            } else {
                registerReceiver(screenReceiver, filter)
            }
        } catch (_: Exception) {
            // The locks still work; only the screen-off mode switch is lost.
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_START -> {
                pcName = intent.getStringExtra(EXTRA_PC_NAME) ?: "PC"
                startInForeground()
                locks.apply(AppVisibility.foreground, AppVisibility.screenOn)
                startCollecting()
            }

            ACTION_MEDIA -> {
                val action = intent.getStringExtra(EXTRA_MEDIA_ACTION)
                if (action != null) ConnectionHolder.sendMedia(action)
            }

            ACTION_DISCONNECT -> {
                ConnectionHolder.disconnect()
            }

            else -> Unit
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        scope.cancel()
        mediaSession?.isActive = false
        mediaSession?.release()
        mediaSession = null
        if (AppVisibility.listener === visibilityListener) AppVisibility.listener = null
        try {
            unregisterReceiver(screenReceiver)
        } catch (_: Exception) {
            // Already unregistered.
        }
        locks.release()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    // --- session state -> notification ---
    private fun startCollecting() {
        if (collecting) return
        collecting = true
        // M8: one collector decides between the connection notification and the media one.
        scope.launch {
            combine(
                ConnectionHolder.state,
                ConnectionHolder.now,
                SettingsStore.lockScreenMedia,
            ) { state, now, lock -> Triple(state, now, lock) }
                .collect { (state, now, lock) -> render(state, now, lock) }
        }
    }

    private fun render(state: ConnState, now: NowPlaying?, lock: Boolean) {
        latestNow = now
        latestLock = lock
        when (state) {
            is ConnState.Disconnected -> {
                showDisconnected()
                stopSelf()
            }
            is ConnState.Reconnecting -> showReconnecting(state.pcName)
            else -> {
                if (lock && now != null && now.hasTrack) showMedia(now) else showConnected()
            }
        }
    }

    private fun startInForeground() {
        val notification = if (latestLock && latestNow?.hasTrack == true) {
            buildMediaNotification(latestNow!!)
        } else {
            buildNotification("Connected to $pcName", ongoing = true, showDisconnect = true)
        }
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(
                    NOTIFICATION_ID,
                    notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE,
                )
            } else {
                startForeground(NOTIFICATION_ID, notification)
            }
        } catch (_: Exception) {
            // A vendor restriction must not crash the app; the session keeps running.
            stopSelf()
        }
    }

    private fun showConnected() {
        push(buildNotification("Connected to $pcName", ongoing = true, showDisconnect = true))
    }

    /** M7: the app is retrying by itself; the locks stay held and the text says so. */
    private fun showReconnecting(name: String) {
        push(buildNotification("Reconnecting to $name…", ongoing = true, showDisconnect = true))
    }

    /** The status pill is red already; this leaves a "Disconnected" notification behind. */
    private fun showDisconnected() {
        push(buildNotification("Disconnected", ongoing = false, showDisconnect = false))
        stopForeground(STOP_FOREGROUND_DETACH)
    }

    private fun push(notification: Notification) {
        try {
            notificationManager()?.notify(NOTIFICATION_ID, notification)
        } catch (_: Exception) {
            // Notifications refused: nothing to show, the app keeps working.
        }
    }

    // --- M8 media notification ---
    private fun showMedia(now: NowPlaying) {
        push(buildMediaNotification(now))
    }

    private fun buildMediaNotification(now: NowPlaying): Notification {
        updateMediaSession(now)
        val builder = Notification.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_media_play)
            .setContentTitle(now.title)
            .setContentText(now.artist.ifBlank { "PC music" })
            .setOnlyAlertOnce(true)
            .setOngoing(true)
            .setAutoCancel(false)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .setContentIntent(openAppIntent())
            .setStyle(
                Notification.MediaStyle()
                    .apply { mediaSession?.let { setMediaSession(it.sessionToken) } }
                    .setShowActionsInCompactView(0, 1, 2)
            )
            .addAction(mediaAction(android.R.drawable.ic_media_previous, "Previous", "prev"))
            .addAction(
                mediaAction(
                    if (now.playing) android.R.drawable.ic_media_pause
                    else android.R.drawable.ic_media_play,
                    if (now.playing) "Pause" else "Play",
                    "playpause",
                )
            )
            .addAction(mediaAction(android.R.drawable.ic_media_next, "Next", "next"))

        artBitmap(now.art)?.let { builder.setLargeIcon(it) }
        return builder.build()
    }

    private fun updateMediaSession(now: NowPlaying) {
        val session = mediaSession ?: return
        val bitmap = artBitmap(now.art)
        val metadata = MediaMetadata.Builder()
            .putString(MediaMetadata.METADATA_KEY_TITLE, now.title)
            .putString(MediaMetadata.METADATA_KEY_ARTIST, now.artist)
            .putLong(MediaMetadata.METADATA_KEY_DURATION, now.durMs)
        if (bitmap != null) metadata.putBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART, bitmap)
        session.setMetadata(metadata.build())

        val actions = PlaybackState.ACTION_PLAY or PlaybackState.ACTION_PAUSE or
            PlaybackState.ACTION_PLAY_PAUSE or PlaybackState.ACTION_SKIP_TO_NEXT or
            PlaybackState.ACTION_SKIP_TO_PREVIOUS or PlaybackState.ACTION_SEEK_TO
        val state = if (now.playing) PlaybackState.STATE_PLAYING else PlaybackState.STATE_PAUSED
        session.setPlaybackState(
            PlaybackState.Builder()
                .setActions(actions)
                .setState(state, now.posMs, if (now.playing) 1f else 0f)
                .build()
        )
    }

    private fun setupMediaSession() {
        mediaSession = MediaSession(this, "PadRemotePC").apply {
            setCallback(object : MediaSession.Callback() {
                override fun onPlay() = ConnectionHolder.sendMedia("playpause")
                override fun onPause() = ConnectionHolder.sendMedia("playpause")
                override fun onSkipToNext() = ConnectionHolder.sendMedia("next")
                override fun onSkipToPrevious() = ConnectionHolder.sendMedia("prev")
                override fun onSeekTo(pos: Long) = ConnectionHolder.seekTo(pos)
            })
            isActive = true
        }
    }

    /** Re-decodes only when the PC sends a new picture, not on every position tick. */
    private fun artBitmap(bytes: ByteArray?): Bitmap? {
        if (bytes == null) {
            artBytes = null
            artBitmap = null
            return null
        }
        if (bytes !== artBytes) {
            artBytes = bytes
            artBitmap = runCatching {
                BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
            }.getOrNull()
        }
        return artBitmap
    }

    private fun mediaAction(icon: Int, title: String, action: String): Notification.Action =
        Notification.Action.Builder(
            icon,
            title,
            PendingIntent.getService(
                this,
                action.hashCode(),
                Intent(this, ConnectionService::class.java)
                    .setAction(ACTION_MEDIA)
                    .putExtra(EXTRA_MEDIA_ACTION, action),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            ),
        ).build()

    // --- shared notification pieces ---
    @Suppress("DEPRECATION")
    private fun buildNotification(
        text: String,
        ongoing: Boolean,
        showDisconnect: Boolean,
    ): Notification {
        val builder = Notification.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
            .setContentTitle("PadRemote")
            .setContentText(text)
            .setOnlyAlertOnce(true)
            .setOngoing(ongoing)
            .setAutoCancel(!ongoing)
            .setContentIntent(openAppIntent())
        if (showDisconnect) {
            builder.addAction(
                android.R.drawable.ic_menu_close_clear_cancel,
                "Disconnect",
                disconnectIntent(),
            )
        }
        return builder.build()
    }

    private fun openAppIntent(): PendingIntent = PendingIntent.getActivity(
        this,
        REQUEST_OPEN,
        Intent(this, MainActivity::class.java),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    private fun disconnectIntent(): PendingIntent = PendingIntent.getService(
        this,
        REQUEST_DISCONNECT,
        Intent(this, ConnectionService::class.java).setAction(ACTION_DISCONNECT),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    private fun createChannel() {
        val manager = notificationManager() ?: return
        val channel = NotificationChannel(
            CHANNEL_ID,
            "Connection and PC music",
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = "Shows whether PadRemote is connected and what the PC is playing"
            setShowBadge(false)
        }
        manager.createNotificationChannel(channel)
    }

    private fun notificationManager(): NotificationManager? =
        getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager

    companion object {
        const val ACTION_START = "com.padremote.app.action.CONNECTED"
        const val ACTION_DISCONNECT = "com.padremote.app.action.DISCONNECT"
        const val ACTION_MEDIA = "com.padremote.app.action.MEDIA"
        const val EXTRA_PC_NAME = "pc_name"
        const val EXTRA_MEDIA_ACTION = "media_action"

        private const val CHANNEL_ID = "connection"
        private const val NOTIFICATION_ID = 42
        private const val REQUEST_OPEN = 10
        private const val REQUEST_DISCONNECT = 11
    }
}
