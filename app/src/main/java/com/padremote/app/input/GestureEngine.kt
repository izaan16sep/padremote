package com.padremote.app.input

import com.padremote.app.Tunables
import com.padremote.app.Tuning
import kotlin.math.abs
import kotlin.math.hypot

/**
 * Pure gesture recognition for the Pad (Section 6, M4). No `android.*` imports, so the
 * JVM unit tests drive it with plain numbers. The view feeds pointer-count changes and
 * gesture deltas in px; the engine decides between cursor movement, two-finger scroll,
 * taps, long-press drag and the fling that starts inertia.
 *
 * Nothing is allocated per event. Output goes through [Sink], implemented by the view:
 * [Sink.onMove] adds raw px to the MOVE accumulator, [Sink.onScroll] adds dp to the scroll
 * accumulator, and the button/fling callbacks go to the TCP control channel.
 *
 * Rules (Section 6):
 *  - one-finger tap: under [tapMaxMs] and under [tapSlopDp] of travel, left click on lift;
 *  - two-finger tap: the same test with two fingers, right click on the last lift;
 *  - long press: still for [longPressMs], then a left button down while the finger drags;
 *  - two-finger drag: scroll, with an axis lock after [axisLockMs] when one axis dominates;
 *  - a second finger re-anchors the gesture (the view supplies no delta for that event), so
 *    the cursor can never jump when a thumb lands.
 */
class GestureEngine(
    private val density: Float,
    private val sink: Sink,
    private val tapMaxMs: Long = Tunables.TAP_MAX_MS,
    private val tapSlopDp: Float = Tunables.TAP_SLOP_DP,
    private val longPressMs: Long = Tunables.LONGPRESS_MS,
    private val axisLockMs: Long = Tunables.AXIS_LOCK_MS,
) {
    /** Implemented by the view; all calls happen on the UI thread. */
    interface Sink {
        fun onMove(dxPx: Float, dyPx: Float)
        fun onScroll(dxDp: Float, dyDp: Float)
        fun onLeftDown()
        fun onLeftUp()
        fun onRightDown()
        fun onRightUp()
        fun onLongPress()
        fun onFling(vxDpPerTick: Float, vyDpPerTick: Float)
    }

    private enum class Mode { IDLE, ONE, TWO, LONG_PRESS, IGNORE }

    private var mode = Mode.IDLE
    private var downTimeMs = 0L
    private var travelDp = 0f
    private var twoTravelDp = 0f
    private var ignoreTravelDp = 0f
    private var tapCandidate = true
    private var twoTapCandidate = false
    private var pendingTwoTap = false
    private var pendingFling = false
    private var longPressFired = false
    private var scrollStartMs = 0L
    private var lastScrollTimeMs = 0L
    private var sumXDp = 0f
    private var sumYDp = 0f
    private var lockAxis = 0          // 0 none, 1 drop y, 2 drop x
    private var vxDpMs = 0f
    private var vyDpMs = 0f

    /**
     * Called on ACTION_DOWN (count 1), ACTION_POINTER_DOWN (count 2+) and
     * ACTION_POINTER_UP (count 1). The view re-anchors its positions before calling, so
     * the transition itself never produces a delta.
     */
    fun pointerCountChanged(count: Int, tMs: Long) {
        when {
            count <= 0 -> up(tMs)
            count == 1 -> when (mode) {
                Mode.IDLE -> startOne(tMs)
                Mode.TWO -> endTwo(tMs)
                else -> Unit
            }
            count == 2 -> when (mode) {
                Mode.ONE -> startTwo(tMs)
                Mode.LONG_PRESS -> {
                    // A second finger while a long-press drag holds the left button:
                    // let go first, then scroll. Never leave the button down.
                    sink.onLeftUp()
                    startTwo(tMs)
                }
                Mode.IGNORE -> {
                    // A finger came back after one lifted: resume scrolling, but never
                    // treat it as a tap (the first finger already decided that).
                    startTwo(tMs)
                    twoTapCandidate = false
                }
                Mode.IDLE -> startOne(tMs)
                else -> Unit
            }
            else -> {
                // Three or more fingers: not a tap. Keep scrolling with the first two.
                twoTapCandidate = false
                tapCandidate = false
            }
        }
    }

    /** One gesture delta in px, already re-anchored by the view after a pointer change. */
    fun move(dxPx: Float, dyPx: Float, tMs: Long) {
        if (!dxPx.isFinite() || !dyPx.isFinite()) return
        val dxDp = if (density > 0f) dxPx / density else 0f
        val dyDp = if (density > 0f) dyPx / density else 0f

        when (mode) {
            Mode.ONE, Mode.LONG_PRESS -> {
                sink.onMove(dxPx, dyPx)
                if (mode == Mode.ONE) {
                    travelDp += hypot(dxDp, dyDp)
                    if (travelDp > tapSlopDp) tapCandidate = false
                }
            }

            Mode.TWO -> {
                twoTravelDp += hypot(dxDp, dyDp)
                if (twoTravelDp > tapSlopDp) twoTapCandidate = false

                sumXDp += dxDp
                sumYDp += dyDp
                if (tMs - scrollStartMs >= axisLockMs && lockAxis == 0) {
                    if (abs(sumXDp) > 2f * abs(sumYDp)) lockAxis = 1
                    else if (abs(sumYDp) > 2f * abs(sumXDp)) lockAxis = 2
                }
                val sx = if (lockAxis == 2) 0f else dxDp
                val sy = if (lockAxis == 1) 0f else dyDp
                sink.onScroll(sx, sy)

                val dt = tMs - lastScrollTimeMs
                if (dt > 0L) {
                    val instX = sx / dt.toFloat()
                    val instY = sy / dt.toFloat()
                    vxDpMs = Tunables.V_SMOOTH * vxDpMs + (1f - Tunables.V_SMOOTH) * instX
                    vyDpMs = Tunables.V_SMOOTH * vyDpMs + (1f - Tunables.V_SMOOTH) * instY
                }
                lastScrollTimeMs = tMs
            }

            Mode.IGNORE -> {
                // One finger is still down after the other lifted. Any real movement
                // means this was not a two-finger tap and must not fling on lift.
                ignoreTravelDp += hypot(dxDp, dyDp)
                if (ignoreTravelDp > tapSlopDp) {
                    pendingTwoTap = false
                    pendingFling = false
                }
            }

            Mode.IDLE -> Unit
        }
    }

    /**
     * Fires the long press when the finger has been still long enough. The view posts this
     * at [longPressMs]; a move beyond the slop makes it a no-op.
     */
    fun tick(tMs: Long) {
        if (mode != Mode.ONE || longPressFired) return
        if (travelDp > tapSlopDp) return
        if (tMs - downTimeMs < longPressMs) return
        longPressFired = true
        tapCandidate = false
        mode = Mode.LONG_PRESS
        sink.onLongPress()
        sink.onLeftDown()
    }

    /** The last finger lifted (ACTION_UP). */
    fun up(tMs: Long) {
        when (mode) {
            Mode.ONE -> {
                if (!longPressFired && tapCandidate && tMs - downTimeMs <= tapMaxMs) {
                    sink.onLeftDown()
                    sink.onLeftUp()
                }
            }

            Mode.LONG_PRESS -> {
                if (longPressFired) sink.onLeftUp()
            }

            Mode.TWO -> {
                if (isTwoFingerTap(tMs)) {
                    sink.onRightDown()
                    sink.onRightUp()
                } else {
                    emitFling()
                }
            }

            Mode.IGNORE -> {
                if (pendingTwoTap) {
                    sink.onRightDown()
                    sink.onRightUp()
                } else if (pendingFling) {
                    emitFling()
                }
            }

            Mode.IDLE -> Unit
        }
        reset()
    }

    /** ACTION_CANCEL, a detached view, or a screen that is going away. */
    fun cancel() {
        if (mode == Mode.LONG_PRESS && longPressFired) sink.onLeftUp()
        reset()
    }

    // --- transitions ---
    private fun startOne(tMs: Long) {
        mode = Mode.ONE
        downTimeMs = tMs
        travelDp = 0f
        tapCandidate = true
        longPressFired = false
        pendingTwoTap = false
        pendingFling = false
    }

    private fun startTwo(tMs: Long) {
        mode = Mode.TWO
        twoTravelDp = 0f
        ignoreTravelDp = 0f
        twoTapCandidate = tapCandidate && (tMs - downTimeMs) <= tapMaxMs
        pendingTwoTap = false
        pendingFling = false
        scrollStartMs = tMs
        lastScrollTimeMs = tMs
        sumXDp = 0f
        sumYDp = 0f
        lockAxis = 0
        vxDpMs = 0f
        vyDpMs = 0f
    }

    private fun endTwo(tMs: Long) {
        pendingTwoTap = isTwoFingerTap(tMs)
        // Do not fling while a finger is still down: wait for the last lift, and only
        // if the scroll was still moving just before the first finger went up.
        pendingFling = !pendingTwoTap && (tMs - lastScrollTimeMs <= FLING_MAX_GAP_MS)
        ignoreTravelDp = 0f
        mode = Mode.IGNORE
    }

    private fun isTwoFingerTap(tMs: Long): Boolean =
        twoTapCandidate &&
            tMs - downTimeMs <= tapMaxMs &&
            twoTravelDp <= tapSlopDp

    private fun emitFling() {
        if (density <= 0f) return
        if (vxDpMs == 0f && vyDpMs == 0f) return
        val msPerTick = 1000f / Tuning.sendHz.coerceAtLeast(1)
        sink.onFling(vxDpMs * msPerTick, vyDpMs * msPerTick)
    }

    private fun reset() {
        mode = Mode.IDLE
        travelDp = 0f
        twoTravelDp = 0f
        ignoreTravelDp = 0f
        tapCandidate = true
        twoTapCandidate = false
        pendingTwoTap = false
        pendingFling = false
        longPressFired = false
        sumXDp = 0f
        sumYDp = 0f
        lockAxis = 0
        vxDpMs = 0f
        vyDpMs = 0f
    }

    private companion object {
        /** A fling only starts if the last scroll sample was this recent. */
        const val FLING_MAX_GAP_MS = 120L
    }
}
