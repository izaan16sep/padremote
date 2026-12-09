package com.padremote.app.input

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Fling decay (Section 5.4, M4): 0.95 friction per tick, stop below 1 unit, cancel. */
class ScrollInertiaTest {

    @Test
    fun decays_by_friction_every_tick_until_below_the_threshold() {
        val inertia = ScrollInertia(friction = 0.95f, minUnits = 1f)
        val out = FloatArray(2)

        inertia.start(100f, -50f)
        assertTrue(inertia.active)

        assertTrue(inertia.step(out))
        assertEquals(100f, out[0], 1e-4f)
        assertEquals(-50f, out[1], 1e-4f)

        assertTrue(inertia.step(out))
        assertEquals(95f, out[0], 1e-4f)
        assertEquals(-47.5f, out[1], 1e-4f)
    }

    @Test
    fun stops_once_the_speed_is_below_the_minimum() {
        val inertia = ScrollInertia(friction = 0.95f, minUnits = 1f)
        val out = FloatArray(2)
        inertia.start(2f, 0f)

        var ticks = 0
        while (inertia.step(out)) {
            ticks++
            if (ticks > 1_000) break
        }

        assertTrue("should stop quickly", ticks in 1..20)
        assertFalse(inertia.active)
        assertFalse(inertia.step(out))
    }

    @Test
    fun a_velocity_below_the_threshold_never_starts() {
        val inertia = ScrollInertia(friction = 0.95f, minUnits = 1f)
        val out = FloatArray(2)

        inertia.start(0.5f, 0.5f)

        assertFalse(inertia.active)
        assertFalse(inertia.step(out))
    }

    @Test
    fun cancel_stops_instantly() {
        val inertia = ScrollInertia()
        val out = FloatArray(2)

        inertia.start(500f, 500f)
        inertia.cancel()

        assertFalse(inertia.active)
        assertFalse(inertia.step(out))
    }

    @Test
    fun a_non_finite_velocity_is_ignored() {
        val inertia = ScrollInertia()

        inertia.start(Float.NaN, 10f)
        assertFalse(inertia.active)

        inertia.start(10f, Float.POSITIVE_INFINITY)
        assertFalse(inertia.active)
    }
}
