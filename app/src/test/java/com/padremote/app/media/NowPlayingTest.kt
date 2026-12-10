package com.padremote.app.media

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** M8: now-playing merging, time formatting and progress. */
class NowPlayingTest {
    private val art = byteArrayOf(1, 2, 3)

    @Test
    fun a_new_track_takes_its_art_and_status() {
        val now = NowLogic.merge(
            previous = null,
            title = "Song", artist = "Band", status = "playing",
            posMs = 1_000, durMs = 200_000, vol = 30, mute = false, art = art,
        )

        assertEquals("Song", now.title)
        assertEquals("Band", now.artist)
        assertTrue(now.playing)
        assertTrue(now.hasTrack)
        assertArrayEquals(art, now.art)
    }

    @Test
    fun the_same_track_keeps_its_art_when_the_position_line_has_none() {
        val first = NowLogic.merge(
            null, "Song", "Band", "playing", 1_000, 200_000, 30, false, art,
        )
        val next = NowLogic.merge(
            first, "Song", "Band", "paused", 2_000, 200_000, 30, false, null,
        )

        assertArrayEquals(art, next.art)
        assertFalse(next.playing)
    }

    @Test
    fun a_different_track_drops_the_old_art() {
        val first = NowLogic.merge(
            null, "Song", "Band", "playing", 1_000, 200_000, 30, false, art,
        )
        val next = NowLogic.merge(
            first, "Other song", "Band", "playing", 0, 0, 30, false, null,
        )

        assertNull(next.art)
    }

    @Test
    fun nothing_playing_is_not_a_track() {
        val now = NowLogic.merge(
            null, "", "", "none", 0, 0, 0, false, null,
        )

        assertFalse(now.hasTrack)
        assertFalse(now.playing)
    }

    @Test
    fun positions_and_volumes_are_clamped() {
        val now = NowLogic.merge(
            null, "Song", "Band", "playing", -5, -1, 140, true, null,
        )

        assertEquals(0L, now.posMs)
        assertEquals(0L, now.durMs)
        assertEquals(100, now.vol)
        assertTrue(now.mute)
    }

    @Test
    fun times_read_as_minutes_and_seconds() {
        assertEquals("0:00", NowLogic.formatMs(0))
        assertEquals("0:07", NowLogic.formatMs(7_000))
        assertEquals("3:45", NowLogic.formatMs(225_000))
        assertEquals("1:02:03", NowLogic.formatMs(3_723_000))
        assertEquals("0:00", NowLogic.formatMs(-1_000))
    }

    @Test
    fun progress_is_a_fraction_of_the_length() {
        assertEquals(0f, NowLogic.progress(0, 0), 0.0001f)
        assertEquals(0.5f, NowLogic.progress(50_000, 100_000), 0.0001f)
        assertEquals(1f, NowLogic.progress(200_000, 100_000), 0.0001f)
    }
}
