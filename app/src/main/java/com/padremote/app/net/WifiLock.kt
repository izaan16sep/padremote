package com.padremote.app.net

import android.content.Context
import android.net.wifi.WifiManager
import android.os.Build

/**
 * Low-latency Wi-Fi lock for the Pad screen (Section 5.5). Non-fatal by design
 * (C-06): if the lock cannot be acquired (Wi-Fi off, tethering, a vendor
 * restriction), the caller keeps the screen-on flag and carries on.
 */
class WifiLock(context: Context) {
    private val manager = context.getSystemService(Context.WIFI_SERVICE) as? WifiManager
    private var lock: WifiManager.WifiLock? = null

    fun acquire() {
        if (lock != null) return
        val wifi = manager ?: return
        try {
            val mode = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                WifiManager.WIFI_MODE_FULL_LOW_LATENCY
            } else {
                WifiManager.WIFI_MODE_FULL_HIGH_PERF
            }
            lock = wifi.createWifiLock(mode, TAG).apply {
                setReferenceCounted(false)
                acquire()
            }
        } catch (_: Exception) {
            lock = null
        }
    }

    fun release() {
        try {
            lock?.release()
        } catch (_: Exception) {
            // Never acquired, or the radio is gone.
        }
        lock = null
    }

    private companion object {
        const val TAG = "PadRemote:pad"
    }
}
