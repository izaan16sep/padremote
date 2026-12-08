package com.padremote.app.net

import org.junit.Assert.assertEquals
import org.junit.Test

/** C-12: the last 20 RTTs drive the overlay's median and max. */
class RttStatsTest {

    @Test
    fun emptyStatsAreSentinelValues() {
        val stats = RttStats(20)
        assertEquals(0, stats.count())
        assertEquals(-1, stats.last())
        assertEquals(-1, stats.median())
        assertEquals(-1, stats.max())
    }

    @Test
    fun lastMedianAndMaxBelowCapacity() {
        val stats = RttStats(20)
        stats.add(10)
        stats.add(30)
        stats.add(20)
        assertEquals(3, stats.count())
        assertEquals(20, stats.last())
        assertEquals(20, stats.median())
        assertEquals(30, stats.max())
    }

    @Test
    fun keepsOnlyTheLastTwentySamples() {
        val stats = RttStats(20)
        for (value in 1..25) stats.add(value)
        assertEquals(20, stats.count())
        assertEquals(25, stats.last())
        assertEquals(25, stats.max())
        // Window is 6..25; lower median is the 10th value, 15.
        assertEquals(15, stats.median())
    }

    @Test
    fun lowSampleIsNotMistakenForSentinel() {
        val stats = RttStats(20)
        stats.add(0)
        stats.add(2)
        assertEquals(0, stats.median())
        assertEquals(2, stats.max())
    }
}
