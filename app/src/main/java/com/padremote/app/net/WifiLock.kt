package com.padremote.app.net

import android.content.Context
import android.net.wifi.WifiManager
import android.os.Build
import com.padremote.app.DebugStats

/**
 * Wi-Fi lock (Section 5.5). In performance mode (C-13) the ConnectionService holds it:
 * low latency only while the app is in the foreground and the screen is on, high
 * performance in the background because low latency does not work there.
 *
 * Non-fatal by design (C-06): if the lock cannot be acquired (Wi-Fi off, tethering, a
 * vendor restriction), the caller carries on.
 */
class WifiLock(context: Context) {
    private val manager = context.getSystemService(Context.WIFI_SERVICE) as? WifiManager
    private var lock: WifiManager.WifiLock? = null
    private var lowLatency = false

    /** True while the lock is actually held (C-12 overlay diagnostic). */
    val isHeld: Boolean get() = lock?.isHeld == true

    /** Acquires the lock, or swaps its mode when [lowLatency] changed (C-13). */
    fun acquire(lowLatency: Boolean = true) {
        if (lock != null && this.lowLatency == lowLatency) return
        release()
        val wifi = manager ?: return
        try {
            val mode = if (lowLatency && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                WifiManager.WIFI_MODE_FULL_LOW_LATENCY
            } else {
                WifiManager.WIFI_MODE_FULL_HIGH_PERF
            }
            lock = wifi.createWifiLock(mode, if (lowLatency) TAG_LOW_LATENCY else TAG_HIGH_PERF).apply {
                setReferenceCounted(false)
                acquire()
            }
            this.lowLatency = lowLatency
        } catch (_: Exception) {
            lock = null
            this.lowLatency = false
        }
        DebugStats.wifiLockHeld = isHeld
    }

    fun release() {
        try {
            lock?.release()
        } catch (_: Exception) {
            // Never acquired, or the radio is gone.
        }
        lock = null
        lowLatency = false
        DebugStats.wifiLockHeld = false
    }

    private companion object {
        const val TAG_LOW_LATENCY = "PadRemote:low-latency"
        const val TAG_HIGH_PERF = "PadRemote:high-perf"
    }
}
