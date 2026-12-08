package com.padremote.app.input

import android.os.Process
import android.os.SystemClock
import com.padremote.app.DebugStats
import com.padremote.app.Tunables
import com.padremote.app.Tuning
import com.padremote.app.net.UdpSender
import java.util.concurrent.locks.LockSupport

/**
 * The fixed-rate sender (Section 5.2). It owns the session's single UDP socket and seq
 * counter (C-07) and is the only thread that touches them: MOVE ticks at SEND_HZ and
 * PING goes out on the same socket every second.
 *
 * Parked when no finger is down (Section 11): it wakes for a touch, or once a second
 * for the ping. `dtMs` is measured per tick and reset to the nominal 8 ms after a park.
 */
class SenderThread(
    private val link: UdpSender,
    private val touch: TouchAccumulator,
    private val density: Float,
    private val onRtt: (Int) -> Unit,
) : Thread("pad-sender") {

    private val accumulator = PointerAccumulator()
    private val raw = FloatArray(2)
    private val out = IntArray(2)

    @Volatile
    private var running = true

    fun unparkSender() = LockSupport.unpark(this)

    fun stopSender() {
        running = false
        LockSupport.unpark(this)
    }

    override fun run() {
        Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_DISPLAY)
        DebugStats.session = link.session
        DebugStats.sendHz = 0

        var smoothed = 0f
        var lastTick = System.nanoTime()
        var nextTick = lastTick
        var nextPing = lastTick + Tunables.PING_INTERVAL_MS * NANOS_PER_MS
        var afterPark = true
        var windowStart = lastTick
        var movesInWindow = 0

        while (running) {
            val now = System.nanoTime()

            val rtt = link.pollPong(SystemClock.elapsedRealtime())
            if (rtt >= 0) {
                DebugStats.rttMs = rtt
                onRtt(rtt)
            }
            if (now - nextPing >= 0L) {
                link.sendPing(SystemClock.elapsedRealtime())
                nextPing = now + Tunables.PING_INTERVAL_MS * NANOS_PER_MS
            }

            if (touch.consumeLift()) {
                accumulator.reset()
                smoothed = 0f
            }

            touch.takeAndZero(raw)
            val hasInput = raw[0] != 0f || raw[1] != 0f
            if (!hasInput) {
                // No finger travel: park until the next touch or the next ping.
                DebugStats.sendHz = 0
                movesInWindow = 0
                windowStart = now
                afterPark = true
                lastTick = now
                nextTick = now
                val wait = minOf(nextPing - now, Tunables.IDLE_PARK_NS)
                if (wait > 0L) LockSupport.parkNanos(wait)
                continue
            }

            if (accumulator.isStalled(raw[0], raw[1])) {
                // C-08 stall guard: drop the excess, reset the remainders.
                accumulator.reset()
                smoothed = 0f
                afterPark = true
                lastTick = System.nanoTime()
                continue
            }

            val dtMs = if (afterPark) {
                Tunables.NOMINAL_TICK_MS
            } else {
                ((now - lastTick) / 1_000_000f).coerceIn(Tunables.TICK_MIN_MS, Tunables.TICK_MAX_MS)
            }
            afterPark = false
            lastTick = now

            if (density > 0f) {
                val dxDp = raw[0] / density
                val dyDp = raw[1] / density
                val v = SpeedCurve.speed(dxDp, dyDp, dtMs)
                smoothed = SpeedCurve.smooth(smoothed, v, Tunables.V_SMOOTH)
                val gain = SpeedCurve.gain(
                    Tuning.speedBase, Tuning.accelA, smoothed, Tuning.v0, Tuning.v1,
                )
                if (accumulator.step(dxDp, dyDp, gain, out)) {
                    link.sendMove(out[0], out[1])
                    DebugStats.lastDx = out[0]
                    DebugStats.lastDy = out[1]
                    movesInWindow++
                }
            }

            if (now - windowStart >= NANOS_PER_S) {
                val elapsed = (now - windowStart).coerceAtLeast(1L)
                DebugStats.sendHz = (movesInWindow * NANOS_PER_S / elapsed).toInt()
                movesInWindow = 0
                windowStart = now
            }

            val period = (NANOS_PER_S.toDouble() / Tuning.sendHz.coerceIn(30, 250)).toLong()
            nextTick += period
            val wait = nextTick - System.nanoTime()
            if (wait > 0L) LockSupport.parkNanos(wait) else nextTick = System.nanoTime()
        }
    }

    private companion object {
        const val NANOS_PER_MS = 1_000_000L
        const val NANOS_PER_S = 1_000_000_000L
    }
}
