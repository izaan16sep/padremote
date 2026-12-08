package com.padremote.app.input

import org.junit.Assert.assertEquals
import org.junit.Test

/** Speed curve maths (Section 5.3, C-05). No Android classes involved. */
class SpeedCurveTest {

    @Test
    fun smoothstep_is_clamped_to_zero_and_one() {
        assertEquals(0f, SpeedCurve.smoothstep(0.05f, 1.2f, 0f), 1e-6f)
        assertEquals(0f, SpeedCurve.smoothstep(0.05f, 1.2f, 0.05f), 1e-6f)
        assertEquals(1f, SpeedCurve.smoothstep(0.05f, 1.2f, 2f), 1e-6f)
    }

    @Test
    fun smoothstep_midpoint_is_one_half() {
        assertEquals(0.5f, SpeedCurve.smoothstep(0f, 1f, 0.5f), 1e-6f)
    }

    @Test
    fun gain_is_base_below_v0_and_base_times_three_above_v1() {
        assertEquals(1.3f, SpeedCurve.gain(1.3f, 2f, 0f, 0.05f, 1.2f), 1e-6f)
        assertEquals(3.9f, SpeedCurve.gain(1.3f, 2f, 1.2f, 0.05f, 1.2f), 1e-5f)
    }

    @Test
    fun speed_smoothing_moves_a_fraction_of_the_way() {
        assertEquals(0.75f, SpeedCurve.smooth(0.5f, 1f, 0.5f), 1e-6f)
        assertEquals(0.5f, SpeedCurve.smooth(0.5f, 0.5f, 0.5f), 1e-6f)
    }

    @Test
    fun speed_is_dp_per_millisecond() {
        assertEquals(0.25f, SpeedCurve.speed(2f, 0f, 8f), 1e-6f)
        assertEquals(0.5f, SpeedCurve.speed(3f, 4f, 10f), 1e-6f)
    }

    @Test
    fun zero_dt_cannot_divide_by_zero() {
        assertEquals(0f, SpeedCurve.speed(2f, 2f, 0f), 0f)
    }
}
