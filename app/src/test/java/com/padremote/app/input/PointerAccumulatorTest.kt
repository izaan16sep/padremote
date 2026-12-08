package com.padremote.app.input

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.roundToInt
import kotlin.math.sin

/** Accumulator rules (C-08, Appendix A, C-05): carry, clamp, stall guard, lift reset. */
class PointerAccumulatorTest {

    @Test
    fun no_drift_over_10000_ticks() {
        val accumulator = PointerAccumulator(pxPerDp = 1f)
        val out = IntArray(2)
        var sentX = 0
        repeat(10_000) {
            if (accumulator.step(0.37f, 0f, 1.3f, out)) sentX += out[0]
        }
        val expected = 0.37f * 1.3f * 10_000f
        assertTrue("sent $sentX, expected about $expected", abs(sentX - expected) <= 1f)
        assertTrue("remainder must stay small", abs(accumulator.remX) <= 0.5f)
    }

    @Test
    fun clamps_each_axis_and_takes_the_remainder_from_the_clamped_value() {
        val accumulator = PointerAccumulator(pxPerDp = 1000f)
        val out = IntArray(2)
        assertTrue(accumulator.step(100f, 100f, 1f, out))
        assertEquals(32767, out[0])
        assertEquals(32767, out[1])
        // C-08: the remainder is fx - ix with the clamped ix, so nothing wraps around.
        assertEquals(100_000f - 32767f, accumulator.remX, 0.01f)
    }

    @Test
    fun clamps_the_negative_direction_too() {
        val accumulator = PointerAccumulator(pxPerDp = 1000f)
        val out = IntArray(2)
        assertTrue(accumulator.step(-100f, 0f, 1f, out))
        assertEquals(-32767, out[0])
    }

    @Test
    fun stall_guard_flags_one_huge_tick() {
        val accumulator = PointerAccumulator()
        assertTrue(accumulator.isStalled(2001f, 0f))
        assertTrue(accumulator.isStalled(0f, -2001f))
        assertFalse(accumulator.isStalled(2000f, 0f))
        assertFalse(accumulator.isStalled(0f, -1999f))
    }

    @Test
    fun reset_on_lift_clears_the_remainder() {
        val accumulator = PointerAccumulator(pxPerDp = 1f)
        val out = IntArray(2)
        assertFalse(accumulator.step(0.4f, 0f, 1f, out))   // carried as 0.4
        accumulator.reset()
        assertFalse(accumulator.step(0.4f, 0f, 1f, out))   // would send 1 without the reset
        assertEquals(0.4f, accumulator.remX, 1e-6f)
    }

    @Test
    fun zero_fraction_sends_nothing_but_keeps_the_carry() {
        val accumulator = PointerAccumulator(pxPerDp = 1f)
        val out = IntArray(2)
        assertFalse(accumulator.step(0.2f, -0.2f, 1f, out))
        assertEquals(0.2f, accumulator.remX, 1e-6f)
        assertEquals(-0.2f, accumulator.remY, 1e-6f)
    }

    @Test
    fun circle_of_radius_150_draws_a_300_px_circle() {
        val accumulator = PointerAccumulator(pxPerDp = 1f)
        val out = IntArray(2)
        val points = 1000
        var sentX = 0
        var sentY = 0
        var maxX = 0
        var maxY = 0
        var prevX = 150
        var prevY = 0

        for (i in 1..points) {
            val angle = 2.0 * Math.PI * i / points
            val x = (150.0 * cos(angle)).roundToInt()
            val y = (150.0 * sin(angle)).roundToInt()
            if (accumulator.step((x - prevX).toFloat(), (y - prevY).toFloat(), 1f, out)) {
                sentX += out[0]
                sentY += out[1]
                maxX = maxOf(maxX, abs(sentX))
                maxY = maxOf(maxY, abs(sentY))
            }
            prevX = x
            prevY = y
        }

        // The circle starts at its right-hand point, so the cursor travels the full
        // diameter (300 px) to the left and only the radius (150 px) up or down.
        // It also closes back on itself (the M1 acceptance shape).
        assertTrue("max x $maxX", maxX in 299..301)
        assertTrue("max y $maxY", maxY in 149..151)
        assertTrue("closed x: $sentX", abs(sentX) <= 1)
        assertTrue("closed y: $sentY", abs(sentY) <= 1)
    }
}
