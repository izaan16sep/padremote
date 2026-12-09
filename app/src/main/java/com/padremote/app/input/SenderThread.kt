package com.padremote.app.input

import android.os.Process
import android.os.SystemClock
import com.padremote.app.DebugStats
import com.padremote.app.Tunables
import com.padremote.app.Tuning
import com.padremote.app.net.RttStats
import com.padremote.app.net.UdpSender
import com.padremote.app.perf.AppVisibility
import com.padremote.app.perf.Keepalive
import java.util.concurrent.locks.LockSupport

/**
 * The fixed-rate sender (Section 5.2). It owns the session's single UDP socket and seq
 * counter (C-07) and is the only thread that touches them: MOVE and SCROLL tick at SEND_HZ
 * and PING goes out on the same socket every KEEPALIVE_MS (C-12).
 *
 * Parked only when no finger is down, nothing moved and no fling is decaying (Section 11):
 * it wakes for a touch, or for the keepalive ping every KEEPALIVE_MS (C-12), or every
 * BG_KEEPALIVE_MS in the background / screen off (C-13). While a finger is down it
 * keeps ticking even if the finger is still, so the first movement is never delayed by a
 * long park. `dtMs` is measured per tick and reset to the nominal 8 ms after a park.
 *
 * RTT is stateless (C-12): the PONG echoes its 32-bit stamp, so several pings may be in
 * flight. While the latest PING has not been answered the thread sleeps in short slices
 * (0.5 ms) so the PONG is read as soon as it arrives; otherwise it would measure its own
 * sleep instead of the network.
 */
class SenderThread(
    private val link: UdpSender,
    private val touch: TouchAccumulator,
    private val scroll: ScrollAccumulator,
    private val density: Float,
    private val onRtt: (Int) -> Unit,
) : Thread("pad-sender") {

    private val accumulator = PointerAccumulator()
    private val inertia = ScrollInertia()
    private val raw = FloatArray(2)
    private val out = IntArray(2)
    private val scrollRaw = FloatArray(2)
    private val scrollOut = IntArray(2)
    private val inertiaOut = FloatArray(2)
    private val rttOut = IntArray(RTT_BATCH)
    private val rttStats = RttStats(Tunables.RTT_WINDOW)

    @Volatile
    private var running = true

    @Volatile
    private var wake = false

    private var lastPingNanos = 0L
    private var lastPongNanos = 0L
    private var lastPillNanos = 0L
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

    /** Starts a scroll fling from the UI thread (units per tick, already signed). */
    fun startFling(vxUnits: Float, vyUnits: Float) {
        inertia.start(vxUnits, vyUnits)
        wake = true
        LockSupport.unpark(this)
    }

    /** Any new touch cancels inertia instantly (Section 5.4). */
    fun cancelFling() {
        inertia.cancel()
    }

    override fun run() {
        Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_DISPLAY)
        DebugStats.session = link.session
        DebugStats.sendHz = 0
        DebugStats.rttLast = -1
        DebugStats.rttMedian = -1
        DebugStats.rttMax = -1
        DebugStats.lastScrollX = 0
        DebugStats.lastScrollY = 0

        var smoothed = 0f
        var lastTick = System.nanoTime()
        var nextTick = lastTick
        var nextPing = lastTick + keepaliveNanos()
        var afterPark = true
        windowStart = lastTick

        while (running) {
            val now = System.nanoTime()

            pollRtt(now)
            if (now - nextPing >= 0L) {
                lastPingNanos = now
                link.sendPing(SystemClock.elapsedRealtime())
                nextPing = now + keepaliveNanos()
            }

            if (touch.consumeLift()) {
                accumulator.reset()
                scroll.reset()
                smoothed = 0f
            }

            touch.takeAndZero(raw)
            scroll.takeAndZero(scrollRaw)
            val hasMove = raw[0] != 0f || raw[1] != 0f
            val hasFingerScroll = scrollRaw[0] != 0f || scrollRaw[1] != 0f
            val hasInertia = inertia.active

            if (!hasMove && !hasFingerScroll && !hasInertia) {
                if (touch.isDown) {
                    // Finger down but still: keep ticking so the first movement is not
                    // delayed, but send nothing.
                    lastTick = now
                    updateWindow(now)
                    nextTick += period()
                    if (nextTick - now < 0L) nextTick = now + period()
                    parkUntil(nextTick, interruptible = false)
                } else {
                    // No finger, no travel and no inertia: park until a touch or the next ping.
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

            val dtMs = if (afterPark) {
                Tunables.NOMINAL_TICK_MS
            } else {
                ((now - lastTick) / 1_000_000f).coerceIn(Tunables.TICK_MIN_MS, Tunables.TICK_MAX_MS)
            }
            afterPark = false
            lastTick = now

            if (hasMove) {
                if (accumulator.isStalled(raw[0], raw[1])) {
                    // C-08 stall guard: drop the excess, reset the remainder.
                    accumulator.reset()
                    smoothed = 0f
                    afterPark = true
                } else if (density > 0f) {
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
            }

            if (hasFingerScroll || hasInertia) {
                sendScroll(hasFingerScroll, hasInertia)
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

    /**
     * Scroll from the same tick as MOVE (Section 5.4). Finger travel is dp; the tunable
     * multiplier and the natural-scroll sign turn it into wheel units. Inertia is already
     * in units per tick. The remainder is carried in [ScrollAccumulator].
     */
    private fun sendScroll(finger: Boolean, hasInertia: Boolean) {
        var ux = 0f
        var uy = 0f
        if (finger) {
            val sign = if (Tuning.naturalScroll) 1f else -1f
            val scale = Tunables.SCROLL_UNITS_PER_DP * Tuning.scrollMultiplier * sign
            ux += scrollRaw[0] * scale
            uy += scrollRaw[1] * scale
        }
        if (hasInertia && inertia.step(inertiaOut)) {
            ux += inertiaOut[0]
            uy += inertiaOut[1]
        }
        if (scroll.isStalled(ux, uy)) {
            scroll.reset()
            inertia.cancel()
            return
        }
        if (scroll.step(ux, uy, scrollOut)) {
            link.sendScroll(scrollOut[0], scrollOut[1])
            DebugStats.lastScrollX = scrollOut[0]
            DebugStats.lastScrollY = scrollOut[1]
        }
    }

    private fun period(): Long =
        (NANOS_PER_S.toDouble() / Tuning.sendHz.coerceIn(30, 250)).toLong()

    private fun keepaliveNanos(): Long =
        Keepalive.intervalMs(
            AppVisibility.foreground && AppVisibility.screenOn,
            Tuning.keepaliveMs,
        )
            .coerceIn(Tunables.KEEPALIVE_MIN_MS, Tunables.KEEPALIVE_MAX_MS) *
            NANOS_PER_MS

    private fun updateWindow(now: Long) {
        if (now - windowStart >= NANOS_PER_S) {
            val elapsed = (now - windowStart).coerceAtLeast(1L)
            DebugStats.sendHz = (movesInWindow * NANOS_PER_S / elapsed).toInt()
            movesInWindow = 0
            windowStart = now
        }
    }

    /**
     * Reads every pending PONG (C-12). RTT statistics update on every PONG, but the
     * status pill is refreshed at most every RTT_PILL_MIN_MS, so 20 Hz pings do not
     * rebuild the pill 20 times a second.
     */
    private fun pollRtt(nowNanos: Long) {
        val count = link.pollPongs(SystemClock.elapsedRealtime(), rttOut)
        if (count == 0) return
        lastPongNanos = nowNanos
        var latest = -1
        for (i in 0 until count) {
            rttStats.add(rttOut[i])
            latest = rttOut[i]
        }
        DebugStats.rttLast = rttStats.last()
        DebugStats.rttMedian = rttStats.median()
        DebugStats.rttMax = rttStats.max()
        if (latest >= 0 && nowNanos - lastPillNanos >= PILL_MIN_NS) {
            lastPillNanos = nowNanos
            onRtt(latest)
        }
    }

    /**
     * Sleeps until [deadline] (System.nanoTime). While the latest PING has not been
     * answered it sleeps in 0.5 ms slices and reads the PONG as soon as it arrives, so
     * RTT is the network round trip and not the length of the sleep. An idle park
     * ([interruptible]) ends early when a touch wakes the thread.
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
            val waitingForPong = lastPingNanos != 0L &&
                now - lastPingNanos < PONG_WAIT_NS &&
                lastPongNanos < lastPingNanos
            if (!waitingForPong) {
                LockSupport.parkNanos(left)
                if (interruptible) wake = false
                return
            }
            LockSupport.parkNanos(minOf(left, POLL_SLICE_NS))
            pollRtt(System.nanoTime())
        }
    }

    private companion object {
        const val NANOS_PER_MS = 1_000_000L
        const val NANOS_PER_S = 1_000_000_000L
        const val POLL_SLICE_NS = 500_000L       // 0.5 ms
        const val PONG_WAIT_NS = 250_000_000L    // stop slicing after 250 ms
        val PILL_MIN_NS = Tunables.RTT_PILL_MIN_MS * NANOS_PER_MS
        const val RTT_BATCH = 8                  // pending PONGs read per poll
    }
}
