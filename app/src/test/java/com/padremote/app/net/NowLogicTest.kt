package com.padremote.app.net

import org.junit.Assert.assertEquals
import org.junit.Test

/** M8: pure progress and display-time behavior. */
class NowLogicTest {
    @Test
    fun progress_is_clamped_and_handles_missing_duration() {
        assertEquals(0f, NowLogic.progress(20L, 0L), 0.0001f)
        assertEquals(0f, NowLogic.progress(-1L, 1000L), 0.0001f)
        assertEquals(0.5f, NowLogic.progress(500L, 1000L), 0.0001f)
        assertEquals(1f, NowLogic.progress(2000L, 1000L), 0.0001f)
    }

    @Test
    fun display_time_uses_minutes_and_hours() {
        assertEquals("0:00", NowLogic.formatTime(-1L))
        assertEquals("1:05", NowLogic.formatTime(65_000L))
        assertEquals("1:01:05", NowLogic.formatTime(3_665_000L))
    }

    @Test
    fun update_keeps_art_when_omitted_and_clears_it_when_track_has_no_art() {
        val initial = NowPlaying(artBase64 = "art")
        val update = NowLogic.update(
            initial,
            "Song",
            "Artist",
            "playing",
            20L,
            100L,
            volumePresent = false,
            volume = null,
            artPresent = false,
            artBase64 = null,
        )
        assertEquals("art", update.artBase64)
        val changed = NowLogic.update(
            update,
            "New song",
            "Artist",
            "paused",
            0L,
            100L,
            volumePresent = true,
            volume = null,
            artPresent = true,
            artBase64 = null,
        )
        assertEquals(null, changed.artBase64)
        assertEquals(null, changed.volume)
    }
}
