package com.padremote.app.net

/** Pure model and formatting helpers for the M8 now-playing screen. */
data class NowPlaying(
    val title: String = "Nothing playing",
    val artist: String = "",
    val status: String = "stopped",
    val positionMs: Long = 0L,
    val durationMs: Long = 0L,
    val volume: Int? = null,
    val artBase64: String? = null,
)

object NowLogic {
    val empty = NowPlaying()

    fun update(
        current: NowPlaying,
        title: String,
        artist: String,
        status: String,
        positionMs: Long,
        durationMs: Long,
        volumePresent: Boolean,
        volume: Int?,
        artPresent: Boolean,
        artBase64: String?,
    ): NowPlaying = NowPlaying(
        title = title.ifBlank { "Nothing playing" },
        artist = artist,
        status = status.takeIf { it in setOf("playing", "paused", "stopped") } ?: "stopped",
        positionMs = positionMs.coerceAtLeast(0L),
        durationMs = durationMs.coerceAtLeast(0L),
        volume = if (volumePresent) volume?.coerceIn(0, 100) else current.volume,
        artBase64 = if (artPresent) artBase64 else current.artBase64,
    )

    fun progress(positionMs: Long, durationMs: Long): Float {
        if (durationMs <= 0L) return 0f
        return (positionMs.coerceIn(0L, durationMs).toDouble() / durationMs).toFloat()
    }

    fun formatTime(milliseconds: Long): String {
        val totalSeconds = milliseconds.coerceAtLeast(0L) / 1000L
        val hours = totalSeconds / 3600L
        val minutes = (totalSeconds / 60L) % 60L
        val seconds = totalSeconds % 60L
        return if (hours > 0L) {
            "%d:%02d:%02d".format(hours, minutes, seconds)
        } else {
            "%d:%02d".format(totalSeconds / 60L, seconds)
        }
    }
}
