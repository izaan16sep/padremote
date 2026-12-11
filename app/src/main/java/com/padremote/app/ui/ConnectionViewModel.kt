package com.padremote.app.ui

import android.os.Build
import androidx.lifecycle.ViewModel
import com.padremote.app.Tunables
import com.padremote.app.net.ConnState
import com.padremote.app.net.ConnectionHolder
import com.padremote.app.net.UdpSender
import kotlinx.coroutines.flow.StateFlow

/**
 * Thin UI facade over the process-level ConnectionHolder (C-13).
 * The ViewModel no longer owns the TCP session or the UDP socket, so swiping the
 * Activity away does not disconnect while the ConnectionService runs.
 */
class ConnectionViewModel : ViewModel() {
    val state: StateFlow<ConnState> = ConnectionHolder.state
    val error: StateFlow<String?> = ConnectionHolder.error

    /** M7: the saved token was refused; the app opens the pairing screen. */
    val pairingRequired: StateFlow<Boolean> = ConnectionHolder.pairingRequired

    fun connect(
        host: String,
        pin: String,
        port: Int = Tunables.TCP_PORT,
        fingerprint: String,
    ) {
        ConnectionHolder.connect(host, pin, port, Build.MODEL ?: "android", fingerprint)
    }

    /** The session's single UDP socket (C-07), available once `welcome` has arrived. */
    fun udpLink(): UdpSender? = ConnectionHolder.udpLink()

    /** Called by the sender thread at most 4 times a second (C-12) for the pill's RTT. */
    fun onRtt(rttMs: Int) = ConnectionHolder.updateRtt(rttMs)

    fun disconnect() {
        ConnectionHolder.disconnect()
    }
}
