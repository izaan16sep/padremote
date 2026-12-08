package com.padremote.app.ui

import android.os.Build
import androidx.lifecycle.ViewModel
import com.padremote.app.Tunables
import com.padremote.app.net.ConnState
import com.padremote.app.net.ControlClient
import com.padremote.app.net.UdpSender
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.StateFlow

/** Holds the connection for the whole Activity (PLAN.md Section 9: ViewModel + StateFlow). */
class ConnectionViewModel : ViewModel() {
    private val client = ControlClient()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    val state: StateFlow<ConnState> = client.state
    val error: StateFlow<String?> = client.error

    fun connect(host: String, pin: String) {
        client.connect(scope, host, Tunables.TCP_PORT, pin, Build.MODEL ?: "android")
    }

    /** The session's single UDP socket (C-07), available once `welcome` has arrived. */
    fun udpLink(): UdpSender? = client.udpLink

    /** Called by the sender thread at most 4 times a second (C-12) for the pill's RTT. */
    fun onRtt(rttMs: Int) = client.updateRtt(rttMs)

    fun disconnect() {
        client.disconnect()
    }

    override fun onCleared() {
        client.disconnect()
        scope.cancel()
    }
}
