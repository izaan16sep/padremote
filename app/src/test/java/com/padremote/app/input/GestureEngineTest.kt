package com.padremote.app.input

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Gesture rules from PLAN.md Section 6 (M4). The engine is pure Kotlin, so the view's
 * pointer-count changes and deltas are simulated with plain numbers: 1 px == 1 dp here
 * (density = 1).
 */
class GestureEngineTest {

    private class Recorder : GestureEngine.Sink {
        val events = mutableListOf<String>()
        var moveX = 0f
        var moveY = 0f
        var scrollX = 0f
        var scrollY = 0f
        var moveCount = 0
        var scrollCount = 0
        var flingX = 0f
        var flingY = 0f
        var flingCount = 0

        override fun onMove(dxPx: Float, dyPx: Float) {
            events += "move"
            moveX += dxPx
            moveY += dyPx
            moveCount++
        }

        override fun onScroll(dxDp: Float, dyDp: Float) {
            events += "scroll"
            scrollX += dxDp
            scrollY += dyDp
            scrollCount++
        }

        override fun onLeftDown() {
            events += "leftDown"
        }

        override fun onLeftUp() {
            events += "leftUp"
        }

        override fun onRightDown() {
            events += "rightDown"
        }

        override fun onRightUp() {
            events += "rightUp"
        }

        override fun onLongPress() {
            events += "longPress"
        }

        override fun onFling(vxDpPerTick: Float, vyDpPerTick: Float) {
            events += "fling"
            flingX = vxDpPerTick
            flingY = vyDpPerTick
            flingCount++
        }
    }

    private fun newEngine(sink: Recorder) = GestureEngine(density = 1f, sink = sink)

    @Test
    fun one_finger_tap_clicks_left_on_lift() {
        val sink = Recorder()
        val engine = newEngine(sink)

        engine.pointerCountChanged(1, 1_000)
        engine.up(1_050)

        assertEquals(listOf("leftDown", "leftUp"), sink.events)
    }

    @Test
    fun tap_just_over_the_time_limit_does_not_click() {
        val sink = Recorder()
        val engine = newEngine(sink)

        engine.pointerCountChanged(1, 1_000)
        engine.up(1_000 + 251)

        assertTrue(sink.events.isEmpty())
    }

    @Test
    fun tap_just_over_the_slop_does_not_click() {
        val sink = Recorder()
        val engine = newEngine(sink)

        engine.pointerCountChanged(1, 1_000)
        engine.move(9f, 0f, 1_010)
        engine.up(1_050)

        assertEquals(listOf("move"), sink.events)
    }

    @Test
    fun two_finger_tap_clicks_right_on_the_last_lift() {
        val sink = Recorder()
        val engine = newEngine(sink)

        engine.pointerCountChanged(1, 1_000)
        engine.pointerCountChanged(2, 1_020)
        engine.pointerCountChanged(1, 1_040)   // one finger lifts, still a tap
        engine.up(1_060)

        assertEquals(listOf("rightDown", "rightUp"), sink.events)
    }

    @Test
    fun long_press_starts_a_drag_and_lift_releases_it() {
        val sink = Recorder()
        val engine = newEngine(sink)

        engine.pointerCountChanged(1, 1_000)
        engine.tick(1_399)
        assertTrue(sink.events.isEmpty())

        engine.tick(1_400)
        engine.move(10f, -4f, 1_450)
        engine.up(1_500)

        assertEquals(listOf("longPress", "leftDown", "move", "leftUp"), sink.events)
        assertEquals(10f, sink.moveX, 0f)
        assertEquals(-4f, sink.moveY, 0f)
    }

    @Test
    fun a_second_finger_never_jumps_the_cursor_and_re_anchors() {
        val sink = Recorder()
        val engine = newEngine(sink)

        engine.pointerCountChanged(1, 1_000)
        engine.move(5f, 0f, 1_010)
        // The view re-anchors at the new centroid before telling the engine about the
        // second finger, so no delta is delivered for this transition.
        engine.pointerCountChanged(2, 1_020)
        engine.move(1f, 0f, 1_030)

        assertEquals(1, sink.moveCount)
        assertEquals(5f, sink.moveX, 0f)
        assertEquals(1, sink.scrollCount)
        assertEquals(1f, sink.scrollX, 0f)
    }

    @Test
    fun long_press_then_a_second_finger_releases_left_before_scrolling() {
        val sink = Recorder()
        val engine = newEngine(sink)

        engine.pointerCountChanged(1, 1_000)
        engine.tick(1_400)
        engine.pointerCountChanged(2, 1_410)

        assertEquals(listOf("longPress", "leftDown", "leftUp"), sink.events)
    }

    @Test
    fun cancel_never_clicks() {
        val sink = Recorder()
        val engine = newEngine(sink)

        engine.pointerCountChanged(1, 1_000)
        engine.cancel()

        assertTrue(sink.events.isEmpty())
    }

    @Test
    fun two_finger_drag_scrolls_and_flings_on_lift() {
        val sink = Recorder()
        val engine = newEngine(sink)

        engine.pointerCountChanged(1, 1_000)
        engine.pointerCountChanged(2, 1_010)
        engine.move(0f, 12f, 1_020)
        engine.move(0f, 12f, 1_030)
        engine.pointerCountChanged(1, 1_040)
        engine.up(1_050)

        assertEquals(2, sink.scrollCount)
        assertEquals(24f, sink.scrollY, 0f)
        assertEquals(1, sink.flingCount)
        assertTrue("fling should continue downward", sink.flingY > 0f)
    }

    @Test
    fun axis_lock_drops_the_smaller_axis_after_80ms() {
        val sink = Recorder()
        val engine = newEngine(sink)

        engine.pointerCountChanged(1, 1_000)
        engine.pointerCountChanged(2, 1_010)
        // Mostly vertical with a little sideways drift; the lock only starts at 80 ms.
        engine.move(1f, 10f, 1_050)
        engine.move(1f, 10f, 1_100)

        assertEquals(2, sink.scrollCount)
        // The first sample keeps both axes, the second drops the small one.
        assertEquals(1f, sink.scrollX, 0.001f)
        assertEquals(20f, sink.scrollY, 0.001f)
    }

    @Test
    fun moving_one_finger_never_clicks_even_after_a_long_press_window() {
        val sink = Recorder()
        val engine = newEngine(sink)

        engine.pointerCountChanged(1, 1_000)
        engine.move(20f, 0f, 1_100)
        engine.tick(1_450)   // past long-press time, but the finger moved
        engine.up(1_500)

        assertFalse(sink.events.contains("leftDown"))
        assertFalse(sink.events.contains("longPress"))
    }
}
