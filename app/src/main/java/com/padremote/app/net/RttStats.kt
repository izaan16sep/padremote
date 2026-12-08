package com.padremote.app.net

import java.util.Arrays

/**
 * The last [capacity] RTT samples, with the median and the max (C-12).
 *
 * Pure JVM code (no android.* imports) so it is unit-tested on the JVM. The sample and
 * scratch arrays are allocated once; [add] and the reads never allocate. Methods are
 * synchronized because the sender thread writes while the debug overlay reads.
 */
class RttStats(private val capacity: Int = DEFAULT_CAPACITY) {
    private val samples = IntArray(capacity)
    private val scratch = IntArray(capacity)
    private var next = 0
    private var size = 0

    @Synchronized
    fun add(rttMs: Int) {
        samples[next] = rttMs
        next = (next + 1) % capacity
        if (size < capacity) size++
    }

    /** Most recent sample, or -1 before the first PONG. */
    @Synchronized
    fun last(): Int =
        if (size == 0) -1 else samples[(next - 1 + capacity) % capacity]

    /** Lower median for an even count (integer), or -1 with no samples. */
    @Synchronized
    fun median(): Int {
        if (size == 0) return -1
        System.arraycopy(samples, 0, scratch, 0, size)
        Arrays.sort(scratch, 0, size)
        return scratch[(size - 1) / 2]
    }

    @Synchronized
    fun max(): Int {
        if (size == 0) return -1
        var value = samples[0]
        for (i in 1 until size) {
            if (samples[i] > value) value = samples[i]
        }
        return value
    }

    @Synchronized
    fun count(): Int = size

    companion object {
        const val DEFAULT_CAPACITY = 20
    }
}
