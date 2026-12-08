package com.padremote.app.service

import android.content.Context
import android.os.PowerManager
import com.padremote.app.Tunables
import com.padremote.app.net.WifiLock

/**
 * Wake and Wi-Fi locks for performance mode (C-13, Section 5.5).
 *
 * While connected, hold both in the foreground AND in the background or while the
 * screen is locked. The Wi-Fi lock is low latency only when the app is foreground and
 * the screen is on; the rest of the time it is high performance. With
 * PERFORMANCE_MODE off, the C-12 battery-first rule applies and the locks are released
 * when the app is backgrounded.
 *
 * Both are optional: a vendor restriction or Wi-Fi being off must never crash or fail
 * the connection (C-06).
 */
class PerformanceLocks(context: Context) {
    private val power = context.getSystemService(Context.POWER_SERVICE) as? PowerManager
    private val wifi = WifiLock(context)
    private var wake: PowerManager.WakeLock? = null

    fun apply(foreground: Boolean, screenOn: Boolean) {
        if (!Tunables.PERFORMANCE_MODE && !foreground) {
            release()
            return
        }
        acquireWake()
        wifi.acquire(lowLatency = foreground && screenOn)
    }

    fun release() {
        val lock = wake
        wake = null
        if (lock != null) {
            try {
                if (lock.isHeld) lock.release()
            } catch (_: Exception) {
                // Already released or the system took it.
            }
        }
        wifi.release()
    }

    private fun acquireWake() {
        if (wake?.isHeld == true) return
        val manager = power ?: return
        try {
            wake = manager.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, TAG).apply {
                setReferenceCounted(false)
                acquire()
            }
        } catch (_: Exception) {
            wake = null
        }
    }

    private companion object {
        const val TAG = "PadRemote:connection"
    }
}
