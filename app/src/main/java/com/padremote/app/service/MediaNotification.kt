package com.padremote.app.service

import android.app.Notification
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.media.MediaMetadata
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.util.Base64
import com.padremote.app.net.NowPlaying

/** Framework MediaSession and lock-screen notification; no AndroidX media dependency. */
class MediaNotification(
    private val context: Context,
    private val onControl: (String, Long?) -> Unit,
) {
    private val session = MediaSession(context, "PadRemote").apply {
        setFlags(
            MediaSession.FLAG_HANDLES_MEDIA_BUTTONS or
                MediaSession.FLAG_HANDLES_TRANSPORT_CONTROLS,
        )
        setCallback(object : MediaSession.Callback() {
            override fun onPlay() = onControl("playpause", null)
            override fun onPause() = onControl("playpause", null)
            override fun onSkipToNext() = onControl("next", null)
            override fun onSkipToPrevious() = onControl("prev", null)
            override fun onSeekTo(pos: Long) = onControl("seek", pos)
        })
    }

    fun notification(
        now: NowPlaying,
        channelId: String,
        openIntent: PendingIntent,
        disconnectIntent: PendingIntent,
    ): Notification {
        updateSession(now)
        val builder = Notification.Builder(context, channelId)
            .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
            .setContentTitle(now.title)
            .setContentText(now.artist.ifBlank { "PC media player" })
            .setOnlyAlertOnce(true)
            .setOngoing(true)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .setContentIntent(openIntent)
            .addAction(action(android.R.drawable.ic_media_previous, "Previous", "prev"))
            .addAction(
                action(
                    if (now.status == "playing") android.R.drawable.ic_media_pause
                    else android.R.drawable.ic_media_play,
                    if (now.status == "playing") "Pause" else "Play",
                    "playpause",
                ),
            )
            .addAction(action(android.R.drawable.ic_media_next, "Next", "next"))
            .addAction(
                Notification.Action.Builder(
                    android.R.drawable.ic_menu_close_clear_cancel,
                    "Disconnect",
                    disconnectIntent,
                ).build(),
            )
        val artwork = decodeArt(now.artBase64)
        if (artwork != null) builder.setLargeIcon(artwork)
        builder.setStyle(
            Notification.MediaStyle()
                .setMediaSession(session.sessionToken)
                .setShowActionsInCompactView(0, 1, 2),
        )
        return builder.build()
    }

    fun setActive(active: Boolean) {
        session.isActive = active
    }

    fun release() {
        session.isActive = false
        session.release()
    }

    private fun updateSession(now: NowPlaying) {
        val metadata = MediaMetadata.Builder()
            .putString(MediaMetadata.METADATA_KEY_TITLE, now.title)
            .putString(MediaMetadata.METADATA_KEY_ARTIST, now.artist)
            .putLong(MediaMetadata.METADATA_KEY_DURATION, now.durationMs)
        decodeArt(now.artBase64)?.let { metadata.putBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART, it) }
        session.setMetadata(metadata.build())

        val state = when (now.status) {
            "playing" -> PlaybackState.STATE_PLAYING
            "paused" -> PlaybackState.STATE_PAUSED
            else -> PlaybackState.STATE_STOPPED
        }
        val actions = PlaybackState.ACTION_PLAY or PlaybackState.ACTION_PAUSE or
            PlaybackState.ACTION_PLAY_PAUSE or PlaybackState.ACTION_SKIP_TO_NEXT or
            PlaybackState.ACTION_SKIP_TO_PREVIOUS or PlaybackState.ACTION_SEEK_TO
        session.setPlaybackState(
            PlaybackState.Builder()
                .setActions(actions)
                .setState(state, now.positionMs, 1.0f)
                .build(),
        )
    }

    private fun action(icon: Int, label: String, action: String): Notification.Action {
        val intent = Intent(context, ConnectionService::class.java)
            .setAction(ConnectionService.ACTION_MEDIA)
            .putExtra(ConnectionService.EXTRA_MEDIA_ACTION, action)
        return Notification.Action.Builder(icon, label, PendingIntent.getService(
            context,
            action.hashCode(),
            intent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )).build()
    }

    private fun decodeArt(encoded: String?): Bitmap? {
        if (encoded.isNullOrBlank()) return null
        return try {
            val bytes = Base64.decode(encoded, Base64.DEFAULT)
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
        } catch (_: IllegalArgumentException) {
            null
        }
    }
}
