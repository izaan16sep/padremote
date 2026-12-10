package com.padremote.app.pc

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** M6: tile colours, hold-to-confirm, the 30 s countdown and the speed choices. */
class PcLogicTest {
    @Test
    fun tile_levels_switch_at_80_and_92() {
        assertEquals(StatLevel.Normal, StatLevel.of(null))
        assertEquals(StatLevel.Normal, StatLevel.of(79))
        assertEquals(StatLevel.Warn, StatLevel.of(80))
        assertEquals(StatLevel.Warn, StatLevel.of(91))
        assertEquals(StatLevel.Critical, StatLevel.of(92))
        assertEquals(StatLevel.Critical, StatLevel.of(100))
    }

    @Test
    fun only_restart_and_shutdown_need_a_hold_and_a_banner() {
        assertFalse(PowerAction.Lock.needsHold)
        assertFalse(PowerAction.Sleep.needsHold)
        assertTrue(PowerAction.Restart.hasCountdown)
        assertTrue(PowerAction.Shutdown.hasCountdown)
        assertEquals("restart", PowerAction.Restart.wire)
    }

    @Test
    fun hold_progress_grows_and_is_confirmed_at_one_second() {
        assertEquals(0f, HoldMath.progress(0L), 0.0001f)
        assertEquals(0.5f, HoldMath.progress(500L), 0.0001f)
        assertEquals(1f, HoldMath.progress(5000L), 0.0001f)
        assertFalse(HoldMath.confirmed(999L))
        assertTrue(HoldMath.confirmed(1000L))
    }

    @Test
    fun countdown_runs_from_30_down_to_0() {
        val pending = PendingPower(PowerAction.Restart, startedMs = 10_000L)
        assertEquals(30, pending.remainingS(10_000L))
        assertEquals(30, pending.remainingS(10_500L))
        assertEquals(29, pending.remainingS(11_001L))
        assertEquals(1, pending.remainingS(39_999L))
        assertEquals(0, pending.remainingS(40_000L))
        assertEquals(0, pending.remainingS(99_000L))
    }

    @Test
    fun countdown_finishes_after_the_delay() {
        val pending = PendingPower(PowerAction.Shutdown, 0L)
        assertFalse(pending.finished(29_999L))
        assertTrue(pending.finished(30_000L))
    }

    @Test
    fun speed_choices_map_to_the_plan_values() {
        assertEquals(0.8f, SpeedOptions.speedBase(0), 0.0001f)
        assertEquals(1.3f, SpeedOptions.speedBase(1), 0.0001f)
        assertEquals(1.8f, SpeedOptions.speedBase(2), 0.0001f)
        assertEquals(2.6f, SpeedOptions.speedBase(3), 0.0001f)
        assertEquals(0.6f, SpeedOptions.scrollMultiplier(0), 0.0001f)
        assertEquals(1.0f, SpeedOptions.scrollMultiplier(1), 0.0001f)
        assertEquals(1.6f, SpeedOptions.scrollMultiplier(2), 0.0001f)
    }

    @Test
    fun a_bad_saved_index_is_clamped() {
        assertEquals(0, SpeedOptions.clampTrackpad(-4))
        assertEquals(3, SpeedOptions.clampTrackpad(99))
        assertEquals(2, SpeedOptions.clampScroll(99))
        assertEquals(4, SpeedOptions.trackpadLabels.size)
        assertEquals(3, SpeedOptions.scrollLabels.size)
    }
}
