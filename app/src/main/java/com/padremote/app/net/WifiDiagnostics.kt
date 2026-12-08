package com.padremote.app.net

import android.content.Context
import android.net.wifi.WifiManager
import android.os.Build

/**
 * Read-only Wi-Fi band and link speed for the debug overlay (C-12). Uses the existing
 * ACCESS_WIFI_STATE permission (Section 9), so it adds no permission and never throws:
 * an unavailable value comes back as -1 / "—".
 */
class WifiDiagnostics(context: Context) {
    private val manager = context.getSystemService(Context.WIFI_SERVICE) as? WifiManager

    fun band(): String {
        val mhz = frequencyMhz()
        return when {
            mhz in 2400..2500 -> "2.4 GHz"
            mhz in 4900..5900 -> "5 GHz"
            mhz in 5925..7125 -> "6 GHz"
            else -> "—"
        }
    }

    @Suppress("DEPRECATION")
    fun linkSpeedMbps(): Int {
        val info = try {
            manager?.connectionInfo
        } catch (_: Exception) {
            null
        } ?: return -1
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                info.txLinkSpeedMbps
            } else {
                info.linkSpeed
            }
        } catch (_: Exception) {
            -1
        }
    }

    private fun frequencyMhz(): Int = try {
        manager?.connectionInfo?.frequency ?: -1
    } catch (_: Exception) {
        -1
    }
}
