package com.padremote.app.pc

import com.padremote.app.Tunables

/** Pure PC-tab logic (M6, C-05: no android.* here, so it runs in JVM unit tests). */

/** One `stats` line from the PC; null means the PC could not measure it (shown as "--"). */
data class PcStats(val cpu: Int?, val gpu: Int?, val ram: Int?)

/** Tile colour: amber at 80% or more, red at 92% or more (Section 7.2). */
enum class StatLevel {
    Normal, Warn, Critical;

    companion object {
        fun of(percent: Int?): StatLevel = when {
            percent == null -> Normal
            percent >= Tunables.STAT_RED_PERCENT -> Critical
            percent >= Tunables.STAT_AMBER_PERCENT -> Warn
            else -> Normal
        }
    }
}

/** The four power buttons. [wire] is the intent name the server's fixed table knows. */
enum class PowerAction(val wire: String, val label: String, val needsHold: Boolean) {
    Lock("lock", "Lock", false),
    Sleep("sleep", "Sleep", false),
    Restart("restart", "Restart", true),
    Shutdown("shutdown", "Shutdown", true);

    /** Restart and Shutdown run on the PC after a delay, so they get the Cancel banner. */
    val hasCountdown: Boolean get() = needsHold
}

object HoldMath {
    /** 0..1 for the progress ring while a finger rests on Restart / Shutdown. */
    fun progress(heldMs: Long, holdMs: Long = Tunables.HOLD_MS): Float {
        if (holdMs <= 0L) return 1f
        return (heldMs.toFloat() / holdMs.toFloat()).coerceIn(0f, 1f)
    }

    fun confirmed(heldMs: Long, holdMs: Long = Tunables.HOLD_MS): Boolean = heldMs >= holdMs
}

/** A Restart or Shutdown the PC is counting down; the clock is passed in (elapsedRealtime). */
data class PendingPower(val action: PowerAction, val startedMs: Long) {
    fun remainingS(nowMs: Long, delayS: Int = Tunables.POWER_DELAY_S): Int {
        val leftMs = delayS * 1000L - (nowMs - startedMs)
        if (leftMs <= 0L) return 0
        return ((leftMs + 999L) / 1000L).toInt()
    }

    fun finished(nowMs: Long, delayS: Int = Tunables.POWER_DELAY_S): Boolean =
        nowMs - startedMs >= delayS * 1000L
}

/** The segmented-control choices (Section 5.3, 5.4) and their numeric values. */
object SpeedOptions {
    val trackpadLabels = listOf("Slow", "Normal", "Fast", "Faster")
    val scrollLabels = listOf("Slow", "Normal", "Fast")

    private val trackpadValues = listOf(
        Tunables.SPEED_BASE_SLOW,
        Tunables.SPEED_BASE_NORMAL,
        Tunables.SPEED_BASE_FAST,
        Tunables.SPEED_BASE_FASTER,
    )
    private val scrollValues = listOf(
        Tunables.SCROLL_SLOW,
        Tunables.SCROLL_NORMAL,
        Tunables.SCROLL_FAST,
    )

    fun clampTrackpad(index: Int): Int = index.coerceIn(0, trackpadValues.size - 1)
    fun clampScroll(index: Int): Int = index.coerceIn(0, scrollValues.size - 1)
    fun speedBase(index: Int): Float = trackpadValues[clampTrackpad(index)]
    fun scrollMultiplier(index: Int): Float = scrollValues[clampScroll(index)]
}
