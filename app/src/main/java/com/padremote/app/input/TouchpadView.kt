package com.padremote.app.input

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import android.os.Build
import android.view.MotionEvent
import android.view.View

/**
 * The trackpad surface (Section 5.1). A plain View inside Compose's AndroidView, so the
 * historical samples are available: every event's whole history is fed to the
 * accumulator, not one point per frame.
 *
 * M3 follows the first pointer only (C-08): a second finger re-anchors the tracking and
 * produces no delta for that event, so a thumb cannot jerk the cursor.
 */
class TouchpadView(context: Context) : View(context) {

    var accumulator: TouchAccumulator? = null
    var onTouchDown: (() -> Unit)? = null

    private var activePointerId = MotionEvent.INVALID_POINTER_ID
    private var lastX = 0f
    private var lastY = 0f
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
                activePointerId = event.getPointerId(0)
                anchorTo(event, 0)
                pressed = true
                invalidate()
            }

            MotionEvent.ACTION_POINTER_DOWN -> reanchor(event)

            MotionEvent.ACTION_POINTER_UP -> {
                if (event.getPointerId(event.actionIndex) == activePointerId) {
                    val next = if (event.actionIndex == 0) 1 else 0
                    activePointerId = event.getPointerId(next)
                    anchorTo(event, next)
                }
            }

            MotionEvent.ACTION_MOVE -> {
                val index = event.findPointerIndex(activePointerId)
                if (index < 0) {
                    hasAnchor = false
                } else {
                    for (sample in 0 until event.historySize) {
                        emit(event.getHistoricalX(index, sample), event.getHistoricalY(index, sample))
                    }
                    emit(event.getX(index), event.getY(index))
                }
            }

            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                activePointerId = MotionEvent.INVALID_POINTER_ID
                hasAnchor = false
                pressed = false
                accumulator?.markLift()
                invalidate()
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

    private fun emit(x: Float, y: Float) {
        if (hasAnchor) {
            val dx = x - lastX
            val dy = y - lastY
            if (dx != 0f || dy != 0f) accumulator?.add(dx, dy)
        }
        lastX = x
        lastY = y
        hasAnchor = true
    }

    private fun anchorTo(event: MotionEvent, index: Int) {
        lastX = event.getX(index)
        lastY = event.getY(index)
        hasAnchor = true
    }

    private fun reanchor(event: MotionEvent) {
        val index = event.findPointerIndex(activePointerId)
        if (index < 0) {
            hasAnchor = false
        } else {
            anchorTo(event, index)
        }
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
    }
}
