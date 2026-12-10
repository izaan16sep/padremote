package com.padremote.app.media

/**
 * Pure now-playing logic (M8, C-05: no android.* here, so it runs in JVM unit tests).
 *
 * The PC sends a `now` line on every change and once a second while playing. Album art
 * only travels on a track change, so [NowLogic.merge] keeps the previous art while the
 * title and artist are unchanged and drops it for a new track.
 */
data class NowPlaying(
    val title: String = "",
    val artist: String = "",
    val status: String = "none",   // none / playing / paused / stopped
    val posMs: Long = 0L,
    val durMs: Long = 0L,
    val vol: Int = 0,
    val mute: Boolean = false,
    val art: ByteArray? = null,
    val track: String = "",
) {
    val playing: Boolean get() = status == "playing"

    /** True when the PC has a track worth showing; [status] "none" means "Nothing playing". */
    val hasTrack: Boolean get() = status != "none" && title.isNotBlank()
}

object NowLogic {
    /** Builds the next UI state, keeping the last art while the track is unchanged. */
    fun merge(
        previous: NowPlaying?,
        title: String,
        artist: String,
        status: String,
        posMs: Long,
        durMs: Long,
        vol: Int,
        mute: Boolean,
        art: ByteArray?,
    ): NowPlaying {
        val track = "$title\u0000$artist"
        val keepArt = art == null && previous != null && previous.track == track
        return NowPlaying(
            title = title,
            artist = artist,
            status = status,
            posMs = posMs.coerceAtLeast(0L),
            durMs = durMs.coerceAtLeast(0L),
            vol = vol.coerceIn(0, 100),
            mute = mute,
            art = art ?: if (keepArt) previous?.art else null,
            track = track,
        )
    }

    /** 0:07, 3:45 or 1:02:03 for a long track. */
    fun formatMs(ms: Long): String {
        val total = (ms.coerceAtLeast(0L) / 1000L)
        val hours = total / 3600L
        val minutes = (total % 3600L) / 60L
        val seconds = total % 60L
        return if (hours > 0L) {
            "$hours:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}"
        } else {
            "$minutes:${seconds.toString().padStart(2, '0')}"
        }
    }

    /** 0..1 for the progress bar; 0 when the length is unknown. */
    fun progress(posMs: Long, durMs: Long): Float {
        if (durMs <= 0L) return 0f
        return (posMs.toFloat() / durMs.toFloat()).coerceIn(0f, 1f)
    }
}
