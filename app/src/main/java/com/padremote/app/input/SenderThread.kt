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
 * Parked only when no finger is down and nothing moved (Section 11): it wakes for a
 * touch, or once a second for the ping. While a finger is down it keeps ticking even if
 * the finger is still, so the first movement is never delayed by a long park.
 * `dtMs` is measured per tick and reset to the nominal 8 ms after a park.
 *
 * RTT is measured when the PONG is read, so while a PING is outstanding the thread
 * sleeps in short slices (0.5 ms) instead of one long park; otherwise it would measure
 * its own sleep instead of the network.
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

    @Volatile
    private var wake = false

    private var lastPingNanos = 0L
    private var windowStart = 0L
    private var movesInWindow = 0

    fun unparkSender() {
        wake = true
        LockSupport.unpark(this)
    }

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
        windowStart = lastTick

        while (running) {
            val now = System.nanoTime()

            pollRtt()
            if (now - nextPing >= 0L) {
                lastPingNanos = now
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
                if (touch.isDown) {
                    // Finger down but still: keep ticking so the first movement is not
                    // delayed, but send nothing.
                    lastTick = now
                    updateWindow(now)
                    nextTick += period()
                    if (nextTick - now < 0L) nextTick = now + period()
                    parkUntil(nextTick, interruptible = false)
                } else {
                    // No finger and no travel: park until a touch or the next ping.
                    DebugStats.sendHz = 0
                    movesInWindow = 0
                    windowStart = now
                    afterPark = true
                    lastTick = now
                    nextTick = now
                    parkUntil(minOf(nextPing, now + Tunables.IDLE_PARK_NS), interruptible = true)
                }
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

            updateWindow(now)

            nextTick += period()
            if (nextTick - System.nanoTime() > 0L) {
                parkUntil(nextTick, interruptible = false)
            } else {
                nextTick = System.nanoTime()
            }
        }
    }

    private fun period(): Long =
        (NANOS_PER_S.toDouble() / Tuning.sendHz.coerceIn(30, 250)).toLong()

    private fun updateWindow(now: Long) {
        if (now - windowStart >= NANOS_PER_S) {
            val elapsed = (now - windowStart).coerceAtLeast(1L)
            DebugStats.sendHz = (movesInWindow * NANOS_PER_S / elapsed).toInt()
            movesInWindow = 0
            windowStart = now
        }
    }

    private fun pollRtt() {
        val rtt = link.pollPong(SystemClock.elapsedRealtime())
        if (rtt >= 0) {
            DebugStats.rttMs = rtt
            onRtt(rtt)
        }
    }

    /**
     * Sleeps until [deadline] (System.nanoTime). While a PING is outstanding it sleeps in
     * 0.5 ms slices and reads the PONG as soon as it arrives, so RTT is the network
     * round trip and not the length of the sleep. An idle park ([interruptible]) ends
     * early when a touch wakes the thread.
     */
    private fun parkUntil(deadline: Long, interruptible: Boolean) {
        while (running) {
            if (interruptible && wake) {
                wake = false
                return
            }
            val now = System.nanoTime()
            val left = deadline - now
            if (left <= 0L) return
            val waitingForPong = link.awaitingPong && now - lastPingNanos < PONG_WAIT_NS
            if (!waitingForPong) {
                LockSupport.parkNanos(left)
                if (interruptible) wake = false
                return
            }
            LockSupport.parkNanos(minOf(left, POLL_SLICE_NS))
            pollRtt()
        }
    }

    private companion object {
        const val NANOS_PER_MS = 1_000_000L
        const val NANOS_PER_S = 1_000_000_000L
        const val POLL_SLICE_NS = 500_000L       // 0.5 ms
        const val PONG_WAIT_NS = 250_000_000L    // stop slicing after 250 ms
    }
}
