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
import android.os.Build
import android.os.IBinder
import com.padremote.app.MainActivity
import com.padremote.app.data.SettingsStore
import com.padremote.app.net.ConnState
import com.padremote.app.net.ConnectionHolder
import com.padremote.app.net.NowPlaying
import com.padremote.app.perf.AppVisibility
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch

/**
 * Foreground service that keeps the session alive and fast (C-13).
 *
 * Started when the connection becomes Connected and stopped on disconnect. It shows a
 * low-importance "PadRemote connected to <PC name>" notification with a Disconnect
 * action, holds the wake + Wi-Fi locks (PerformanceLocks) in the foreground and in the
 * background or while locked, and survives the Activity, so swiping the app away from
 * recent apps does not disconnect.
 *
 * If POST_NOTIFICATIONS was refused the service still runs; the system just hides the
 * notification.
 */
class ConnectionService : Service() {
    private lateinit var locks: PerformanceLocks
    private lateinit var mediaNotification: MediaNotification
    private var pcName: String = "PC"
    private var nowPlaying = NowPlaying()
    private var mediaEnabled = true
    private var foregroundStarted = false
    private var connectionActive = false
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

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
        mediaNotification = MediaNotification(this) { action, position ->
            ConnectionHolder.sendMediaAction(action, position)
        }
        createChannel()
        AppVisibility.listener = visibilityListener
        scope.launch {
            SettingsStore.lockScreenMedia.collect { enabled ->
                mediaEnabled = enabled
                mediaNotification.setActive(enabled && foregroundStarted && connectionActive)
                refreshForegroundNotification()
            }
        }
        scope.launch {
            ConnectionHolder.nowPlaying.collect {
                nowPlaying = it
                refreshForegroundNotification()
            }
        }
        // Watch the session: a real drop updates the notification and stops the service.
        // This does not depend on the holder being able to start a service in the
        // background, so the "Disconnected" state is shown even while locked.
        scope.launch {
            ConnectionHolder.state.collect { state ->
                when (state) {
                    is ConnState.Disconnected -> {
                        showDisconnected()
                        stopSelf()
                    }
                    // M7: a drop no longer stops the service (C-13). The locks stay held
                    // through the retry loop; only a real Disconnected ends the service.
                    is ConnState.Reconnecting -> showReconnecting(state.pcName)
                    else -> Unit
                }
            }
        }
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
            }

            ACTION_DISCONNECT -> {
                ConnectionHolder.disconnect()
            }

            ACTION_MEDIA -> {
                val action = intent.getStringExtra(EXTRA_MEDIA_ACTION)
                if (!action.isNullOrBlank()) {
                    val position = if (intent.hasExtra(EXTRA_MEDIA_POSITION)) {
                        intent.getLongExtra(EXTRA_MEDIA_POSITION, 0L)
                    } else {
                        null
                    }
                    ConnectionHolder.sendMediaAction(action, position)
                }
            }

            else -> Unit
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        scope.cancel()
        if (AppVisibility.listener === visibilityListener) AppVisibility.listener = null
        try {
            unregisterReceiver(screenReceiver)
        } catch (_: Exception) {
            // Already unregistered.
        }
        locks.release()
        mediaNotification.release()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun startInForeground() {
        foregroundStarted = true
        connectionActive = true
        mediaNotification.setActive(mediaEnabled && connectionActive)
        val notification = buildNotification(
            text = "Connected to $pcName",
            ongoing = true,
            showDisconnect = true,
        )
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(
                    NOTIFICATION_ID,
                    notification,
                    foregroundServiceType(),
                )
            } else {
                startForeground(NOTIFICATION_ID, notification)
            }
        } catch (_: Exception) {
            // A vendor restriction must not crash the app; the session keeps running.
            stopSelf()
        }
    }

    private fun refreshForegroundNotification() {
        if (!foregroundStarted) return
        mediaNotification.setActive(mediaEnabled && connectionActive)
        try {
            val notification = buildNotification(
                text = if (connectionActive) "Connected to $pcName" else "Reconnecting to $pcName…",
                ongoing = true,
                showDisconnect = true,
            )
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(NOTIFICATION_ID, notification, foregroundServiceType())
            } else {
                startForeground(NOTIFICATION_ID, notification)
            }
        } catch (_: Exception) {
            // Notification restrictions do not interrupt the connection.
        }
    }

    private fun foregroundServiceType(): Int =
        ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE or
            if (mediaEnabled && connectionActive) {
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK
            } else {
                0
            }

    /**
     * M7: the app is retrying by itself. The service and its locks keep running, so the
     * notification just says what is happening instead of ending the session.
     */
    private fun showReconnecting(name: String) {
        connectionActive = false
        mediaNotification.setActive(false)
        val notification = buildNotification(
            text = "Reconnecting to $name…",
            ongoing = true,
            showDisconnect = true,
        )
        try {
            notificationManager()?.notify(NOTIFICATION_ID, notification)
        } catch (_: Exception) {
            // Notifications refused: the pill still shows the retry.
        }
    }

    /** The status pill is red already; this leaves a "Disconnected" notification behind. */
    private fun showDisconnected() {
        foregroundStarted = false
        connectionActive = false
        mediaNotification.setActive(false)
        val notification = buildNotification(
            text = "Disconnected",
            ongoing = false,
            showDisconnect = false,
        )
        try {
            notificationManager()?.notify(NOTIFICATION_ID, notification)
        } catch (_: Exception) {
            // Notifications refused: nothing to show, the app keeps working.
        }
        stopForeground(STOP_FOREGROUND_DETACH)
    }

    @Suppress("DEPRECATION")
    private fun buildNotification(
        text: String,
        ongoing: Boolean,
        showDisconnect: Boolean,
    ): Notification {
        if (mediaEnabled && connectionActive && showDisconnect) {
            return mediaNotification.notification(
                nowPlaying,
                CHANNEL_ID,
                openAppIntent(),
                disconnectIntent(),
            )
        }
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
            "Connection",
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = "Shows whether PadRemote is connected"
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
        const val EXTRA_MEDIA_POSITION = "media_position"

        private const val CHANNEL_ID = "connection"
        private const val NOTIFICATION_ID = 42
        private const val REQUEST_OPEN = 10
        private const val REQUEST_DISCONNECT = 11
    }
}
