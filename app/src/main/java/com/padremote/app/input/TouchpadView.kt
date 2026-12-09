package com.padremote.app.input

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import android.os.Build
import android.os.SystemClock
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import com.padremote.app.Tunables

/**
 * The trackpad surface (Section 5.1, M3/M4). A plain View inside Compose's AndroidView,
 * so the historical samples are available: every event's whole history is fed to the
 * gesture engine, not one point per frame.
 *
 * M4 feeds [GestureEngine] with pointer-count changes and gesture deltas. The engine
 * decides between cursor movement, two-finger scroll, taps, long-press drag and fling.
 * The view tracks every pointer by ID and re-anchors on a count change, so a thumb on the
 * Left button or a second finger on the pad can never jerk the cursor.
 */
class TouchpadView(context: Context) : View(context) {

    var accumulator: TouchAccumulator? = null
    var scrollAccumulator: ScrollAccumulator? = null
    var onTouchDown: (() -> Unit)? = null
    var onButton: ((Char, Boolean) -> Unit)? = null
    var onFling: ((Float, Float) -> Unit)? = null
    var onCancelFling: (() -> Unit)? = null

    private val sink = object : GestureEngine.Sink {
        override fun onMove(dxPx: Float, dyPx: Float) {
            accumulator?.add(dxPx, dyPx)
        }

        override fun onScroll(dxDp: Float, dyDp: Float) {
            scrollAccumulator?.add(dxDp, dyDp)
        }

        override fun onLeftDown() {
            onButton?.invoke('l', true)
        }

        override fun onLeftUp() {
            onButton?.invoke('l', false)
        }

        override fun onRightDown() {
            onButton?.invoke('r', true)
        }

        override fun onRightUp() {
            onButton?.invoke('r', false)
        }

        override fun onLongPress() {
            performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
        }

        override fun onFling(vxDpPerTick: Float, vyDpPerTick: Float) {
            this@TouchpadView.onFling?.invoke(vxDpPerTick, vyDpPerTick)
        }
    }

    private val engine = GestureEngine(resources.displayMetrics.density, sink)
    private val longPress = Runnable { engine.tick(SystemClock.uptimeMillis()) }

    private val ids = IntArray(MAX_POINTERS)
    private val xs = FloatArray(MAX_POINTERS)
    private val ys = FloatArray(MAX_POINTERS)
    private var pointerCount = 0
    private var anchorX = 0f
    private var anchorY = 0f
    private var hasAnchor = false
    private var pressed = false
    private val highlight = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE }
    private val bounds = RectF()

    init {
        isClickable = true
        isFocusable = true
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                // Stop vsync batching: samples reach us as they happen (Section 5.1).
                requestUnbufferedDispatch(event)
                accumulator?.markDown()
                onTouchDown?.invoke()
                onCancelFling?.invoke()
                pointerCount = 0
                addPointer(event, event.actionIndex)
                engine.pointerCountChanged(1, event.eventTime)
                reanchor()
                pressed = true
                postDelayed(longPress, Tunables.LONGPRESS_MS + LONGPRESS_SLACK_MS)
                invalidate()
            }

            MotionEvent.ACTION_POINTER_DOWN -> {
                syncPointers(event)
                addPointer(event, event.actionIndex)
                engine.pointerCountChanged(pointerCount, event.eventTime)
                reanchor()
                removeCallbacks(longPress)
            }

            MotionEvent.ACTION_MOVE -> {
                for (sample in 0 until event.historySize) {
                    feedMove(event, sample)
                }
                feedMove(event, -1)
            }

            MotionEvent.ACTION_POINTER_UP -> {
                syncPointers(event)
                removePointer(event.getPointerId(event.actionIndex))
                engine.pointerCountChanged(pointerCount, event.eventTime)
                reanchor()
            }

            MotionEvent.ACTION_UP -> {
                removeCallbacks(longPress)
                updatePointer(event, event.actionIndex)
                engine.up(event.eventTime)
                endGesture()
            }

            MotionEvent.ACTION_CANCEL -> {
                removeCallbacks(longPress)
                engine.cancel()
                endGesture()
            }
        }
        return true
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        super.onSizeChanged(w, h, oldw, oldh)
        bounds.set(0f, 0f, w.toFloat(), h.toFloat())
        applyGestureExclusion()
    }

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        applyGestureExclusion()
    }

    override fun onDetachedFromWindow() {
        removeCallbacks(longPress)
        engine.cancel()
        accumulator?.markLift()
        scrollAccumulator?.clear()
        scrollAccumulator?.reset()
        super.onDetachedFromWindow()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (!pressed) return
        highlight.alpha = 18   // cheap, subtle touch highlight (Section 7.1)
        val inset = 2f
        canvas.drawRoundRect(
            bounds.left + inset, bounds.top + inset, bounds.right - inset, bounds.bottom - inset,
            ROUND_DP * resources.displayMetrics.density, ROUND_DP * resources.displayMetrics.density,
            highlight,
        )
    }

    // --- pointer tracking ---
    private fun addPointer(event: MotionEvent, index: Int) {
        if (pointerCount >= MAX_POINTERS) return
        ids[pointerCount] = event.getPointerId(index)
        xs[pointerCount] = event.getX(index)
        ys[pointerCount] = event.getY(index)
        pointerCount++
    }

    private fun removePointer(id: Int) {
        var i = 0
        while (i < pointerCount) {
            if (ids[i] == id) {
                for (j in i until pointerCount - 1) {
                    ids[j] = ids[j + 1]
                    xs[j] = xs[j + 1]
                    ys[j] = ys[j + 1]
                }
                pointerCount--
                return
            }
            i++
        }
    }

    private fun updatePointer(event: MotionEvent, index: Int) {
        val id = event.getPointerId(index)
        for (i in 0 until pointerCount) {
            if (ids[i] == id) {
                xs[i] = event.getX(index)
                ys[i] = event.getY(index)
                return
            }
        }
    }

    private fun syncPointers(event: MotionEvent) {
        for (i in 0 until pointerCount) {
            val index = event.findPointerIndex(ids[i])
            if (index >= 0) {
                xs[i] = event.getX(index)
                ys[i] = event.getY(index)
            }
        }
    }

    private fun feedMove(event: MotionEvent, historyIndex: Int) {
        for (i in 0 until pointerCount) {
            val index = event.findPointerIndex(ids[i])
            if (index < 0) continue
            if (historyIndex >= 0) {
                xs[i] = event.getHistoricalX(index, historyIndex)
                ys[i] = event.getHistoricalY(index, historyIndex)
            } else {
                xs[i] = event.getX(index)
                ys[i] = event.getY(index)
            }
        }
        if (pointerCount == 0) return

        val cx = centroidX()
        val cy = centroidY()
        if (!hasAnchor) {
            anchorX = cx
            anchorY = cy
            hasAnchor = true
            return
        }
        val dx = cx - anchorX
        val dy = cy - anchorY
        if (dx != 0f || dy != 0f) {
            val t = if (historyIndex >= 0) {
                event.getHistoricalEventTime(historyIndex)
            } else {
                event.eventTime
            }
            engine.move(dx, dy, t)
        }
        anchorX = cx
        anchorY = cy
    }

    private fun centroidX(): Float {
        if (pointerCount <= 0) return 0f
        val n = minOf(pointerCount, 2)
        var sum = 0f
        for (i in 0 until n) sum += xs[i]
        return sum / n
    }

    private fun centroidY(): Float {
        if (pointerCount <= 0) return 0f
        val n = minOf(pointerCount, 2)
        var sum = 0f
        for (i in 0 until n) sum += ys[i]
        return sum / n
    }

    private fun reanchor() {
        anchorX = centroidX()
        anchorY = centroidY()
        hasAnchor = true
    }

    private fun endGesture() {
        pointerCount = 0
        hasAnchor = false
        pressed = false
        accumulator?.markLift()
        invalidate()
    }

    private fun applyGestureExclusion() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) return
        val rect = Rect()
        if (getGlobalVisibleRect(rect)) {
            systemGestureExclusionRects = listOf(rect)
        }
    }

    private companion object {
        const val ROUND_DP = 28f
        const val MAX_POINTERS = 10
        const val LONGPRESS_SLACK_MS = 10L
    }
}
