package com.padremote.app.net

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Best-effort Wi-Fi binding (C-06). Requests a Wi-Fi network, binds the process only
 * if the callback arrives within [BIND_TIMEOUT_MS], and gives up quietly otherwise.
 *
 * It never blocks or delays the connection: the TCP/UDP sockets are opened in
 * parallel. When the phone is the hotspot it is not a Wi-Fi client, so the request
 * normally never satisfies; that is fine, because the PC's address is on the
 * hotspot's own subnet and cannot leak to mobile data.
 */
class NetworkBinder(context: Context) {
    private val manager =
        context.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var callback: ConnectivityManager.NetworkCallback? = null

    @Volatile
    private var bound: Network? = null

    fun start() {
        val cm = manager ?: return
        if (callback != null) return
        val request = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
            .build()
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                try {
                    cm.bindProcessToNetwork(network)
                    bound = network
                } catch (_: Exception) {
                    // Binding is optional; the default network still works.
                }
            }

            override fun onLost(network: Network) {
                if (bound == network) bound = null
            }
        }
        callback = cb
        try {
            cm.requestNetwork(request, cb)
        } catch (_: Exception) {
            callback = null
            return
        }
        scope.launch {
            delay(BIND_TIMEOUT_MS)
            if (bound == null) stop()   // C-06: no callback in 3 s -> connect unbound
        }
    }

    fun stop() {
        val cm = manager ?: return
        callback?.let {
            try {
                cm.unregisterNetworkCallback(it)
            } catch (_: Exception) {
                // Already unregistered.
            }
        }
        callback = null
        if (bound != null) {
            try {
                cm.bindProcessToNetwork(null)
            } catch (_: Exception) {
                // Nothing bound.
            }
            bound = null
        }
    }

    private companion object {
        const val BIND_TIMEOUT_MS = 3_000L
    }
}
