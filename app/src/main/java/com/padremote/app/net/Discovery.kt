package com.padremote.app.net

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.os.Build
import com.padremote.app.Tunables
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.coroutines.resume

/** One PC found by NsdManager. */
data class DiscoveredPc(val host: String, val port: Int, val name: String)

/**
 * M7 discovery with NsdManager (Section 4.3). The PC advertises `_padremote._tcp` with
 * zeroconf. NSD is best-effort: a missing service, a refused start or a timeout simply
 * returns null and the reconnect loop keeps trying the last known IP. No new permission
 * is needed (INTERNET is already in Section 9).
 */
class Discovery(context: Context) {
    private val manager: NsdManager? =
        context.applicationContext.getSystemService(Context.NSD_SERVICE) as? NsdManager

    suspend fun findPc(timeoutMs: Long = Tunables.DISCOVERY_TIMEOUT_MS): DiscoveredPc? {
        val nsd = manager ?: return null
        return withTimeoutOrNull(timeoutMs) {
            suspendCancellableCoroutine<DiscoveredPc?> { cont ->
                val finished = AtomicBoolean(false)
                var listenerRef: NsdManager.DiscoveryListener? = null

                fun finish(pc: DiscoveredPc?) {
                    if (!finished.compareAndSet(false, true)) return
                    try {
                        listenerRef?.let { nsd.stopServiceDiscovery(it) }
                    } catch (_: Exception) {
                        // Already stopped or NSD went away.
                    }
                    if (cont.isActive) cont.resume(pc)
                }

                val listener = object : NsdManager.DiscoveryListener {
                    override fun onDiscoveryStarted(serviceType: String?) = Unit

                    override fun onStartDiscoveryFailed(serviceType: String?, errorCode: Int) {
                        finish(null)
                    }

                    override fun onStopDiscoveryFailed(serviceType: String?, errorCode: Int) = Unit

                    override fun onDiscoveryStopped(serviceType: String?) = Unit

                    override fun onServiceLost(serviceInfo: NsdServiceInfo?) = Unit

                    override fun onServiceFound(serviceInfo: NsdServiceInfo?) {
                        if (serviceInfo == null || finished.get()) return
                        if (!matchesType(serviceInfo.serviceType)) return
                        try {
                            nsd.resolveService(
                                serviceInfo,
                                object : NsdManager.ResolveListener {
                                    override fun onResolveFailed(info: NsdServiceInfo?, errorCode: Int) {
                                        // Keep discovering: another PC or a retry may resolve.
                                    }

                                    override fun onServiceResolved(info: NsdServiceInfo?) {
                                        val pc = info?.let { toPc(it) }
                                        if (pc != null) finish(pc)
                                    }
                                },
                            )
                        } catch (_: Exception) {
                            // A busy resolver on some phones; the timeout handles it.
                        }
                    }
                }

                listenerRef = listener
                cont.invokeOnCancellation { finish(null) }
                try {
                    nsd.discoverServices(
                        Tunables.NSD_SERVICE_TYPE,
                        NsdManager.PROTOCOL_DNS_SD,
                        listener,
                    )
                } catch (_: Exception) {
                    finish(null)
                }
            }
        }
    }

    private fun matchesType(type: String?): Boolean =
        type?.trimEnd('.') == Tunables.NSD_SERVICE_TYPE.trimEnd('.')

    private fun toPc(info: NsdServiceInfo): DiscoveredPc? {
        val host = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            info.hostAddresses.firstOrNull()?.hostAddress
        } else {
            @Suppress("DEPRECATION")
            info.host?.hostAddress
        } ?: return null
        val clean = if (host.startsWith("::ffff:")) host.substring(7) else host
        if (info.port !in 1..65535) return null
        return DiscoveredPc(clean, info.port, info.serviceName ?: "PC")
    }
}
