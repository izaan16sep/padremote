package com.padremote.app.input

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

/** Scroll remainder carry, clamp and stall guard (Section 5.4, M4). */
class ScrollAccumulatorTest {

    @Test
    fun no_drift_over_10000_ticks() {
        val accumulator = ScrollAccumulator()
        val out = IntArray(2)
        var sentX = 0
        repeat(10_000) {
            if (accumulator.step(0.37f, 0f, out)) sentX += out[0]
        }
        val expected = 0.37f * 10_000f
        assertTrue("sent $sentX, expected about $expected", abs(sentX - expected) <= 1f)
        assertTrue("remainder must stay small", abs(accumulator.remX) <= 0.5f)
    }

    @Test
    fun carries_a_fraction_until_it_adds_up() {
        val accumulator = ScrollAccumulator()
        val out = IntArray(2)

        assertFalse(accumulator.step(0.2f, 0f, out))
        assertEquals(0.2f, accumulator.remX, 1e-6f)
        assertFalse(accumulator.step(0.2f, 0f, out))
        assertTrue(accumulator.step(0.2f, 0f, out))
        assertEquals(1, out[0])
    }

    @Test
    fun clamps_each_axis_to_the_i16_field() {
        val accumulator = ScrollAccumulator()
        val out = IntArray(2)

        assertTrue(accumulator.step(40_000f, -40_000f, out))
        assertEquals(32767, out[0])
        assertEquals(-32767, out[1])
    }

    @Test
    fun zero_units_sends_nothing() {
        val accumulator = ScrollAccumulator()
        val out = IntArray(2)

        assertFalse(accumulator.step(0f, 0f, out))
    }

    @Test
    fun stall_guard_flags_one_huge_tick() {
        val accumulator = ScrollAccumulator()
        assertTrue(accumulator.isStalled(2001f, 0f))
        assertTrue(accumulator.isStalled(0f, -2001f))
        assertFalse(accumulator.isStalled(2000f, 0f))
    }

    @Test
    fun reset_on_lift_clears_the_remainder() {
        val accumulator = ScrollAccumulator()
        val out = IntArray(2)

        assertFalse(accumulator.step(0.4f, 0f, out))
        accumulator.reset()
        assertFalse(accumulator.step(0.4f, 0f, out))
        assertEquals(0.4f, accumulator.remX, 1e-6f)
    }

    @Test
    fun add_and_take_accumulates_between_ticks() {
        val accumulator = ScrollAccumulator()
        val raw = FloatArray(2)

        accumulator.add(1.5f, -2.5f)
        accumulator.add(0.5f, 0.5f)
        accumulator.takeAndZero(raw)
        assertEquals(2f, raw[0], 1e-6f)
        assertEquals(-2f, raw[1], 1e-6f)

        accumulator.takeAndZero(raw)
        assertEquals(0f, raw[0], 0f)
        assertEquals(0f, raw[1], 0f)
    }
}
