package com.padremote.app.net

import android.os.SystemClock
import com.padremote.app.Tunables
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.io.BufferedReader
import java.io.IOException
import java.io.InputStreamReader
import java.io.OutputStream
import java.net.ConnectException
import java.net.InetSocketAddress
import java.net.Socket
import java.net.SocketException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import kotlin.coroutines.coroutineContext

/**
 * TCP control channel (PLAN.md Section 4.2, M2): hello/welcome, the 2 s heartbeat,
 * and the UDP PING loop that produces the RTT shown in the status pill.
 * All socket calls run on the IO dispatcher, never on the main thread (rule 6).
 */
class ControlClient {
    private val _state = MutableStateFlow<ConnState>(ConnState.Disconnected())
    val state: StateFlow<ConnState> = _state.asStateFlow()

    private val _error = MutableStateFlow<String?>(null)
    val error: StateFlow<String?> = _error.asStateFlow()

    private var job: Job? = null
    private var socket: Socket? = null
    private var udp: UdpPing? = null

    fun connect(scope: CoroutineScope, host: String, port: Int, pin: String, device: String) {
        disconnect()
        _error.value = null
        _state.value = ConnState.Connecting
        job = scope.launch(Dispatchers.IO) {
            try {
                runSession(host.trim(), port, pin, device)
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (exc: Exception) {
                if (isActive) {
                    _error.value = describe(exc)
                    _state.value = ConnState.Disconnected()
                }
            } finally {
                closeQuietly()
            }
        }
    }

    fun disconnect() {
        job?.cancel()
        job = null
        closeQuietly()
        if (_state.value !is ConnState.Disconnected) {
            _state.value = ConnState.Disconnected()
        }
    }

    // --- session ---
    private suspend fun runSession(host: String, port: Int, pin: String, device: String) {
        val sock = Socket()
        socket = sock
        sock.connect(InetSocketAddress(host, port), Tunables.CONNECT_TIMEOUT_MS)
        sock.tcpNoDelay = true
        // Bounded handshake only; cleared once the session is live.
        sock.soTimeout = Tunables.CONNECT_TIMEOUT_MS

        val out = sock.getOutputStream()
        val reader = BufferedReader(InputStreamReader(sock.getInputStream(), Charsets.UTF_8))

        sendLine(out, hello(pin, device))
        val welcome = readJson(reader) ?: throw IOException("The PC closed the connection before saying welcome.")
        when (welcome.optString("t")) {
            "denied" -> {
                _error.value = welcome.optString("reason").ifBlank { "The PC refused the connection." }
                _state.value = ConnState.Disconnected()
                return
            }
            "welcome" -> Unit
            else -> throw IOException("Unexpected reply from the PC: ${welcome.optString("t")}")
        }

        // The server issues 1..2^32-1; org.json returns a Long above 2^31-1, so getInt
        // would throw. The two's-complement Int still encodes the correct u32 on the wire.
        val session = welcome.getLong("session").toInt()
        val pcName = welcome.optString("pc", "PC")
        val pinger = UdpPing(host, welcome.optInt("udp_port", Tunables.UDP_PORT), session)
        udp = pinger
        sock.soTimeout = 0

        var lastRx = SystemClock.elapsedRealtime()
        coroutineContext.ensureActive()   // the user may have cancelled during the handshake
        _state.value = ConnState.Connected(pcName, null)

        coroutineScope {
            launch {
                // TCP heartbeat (Section 4.2): a line every 2 s, 6 s of silence = gone.
                while (isActive) {
                    delay(Tunables.HEARTBEAT_S * 1000L)
                    val silentMs = SystemClock.elapsedRealtime() - lastRx
                    if (silentMs > Tunables.TIMEOUT_S * 1000L) {
                        // Closing the socket is what unblocks the reader in time to report this.
                        closeQuietly()
                        throw IOException("No reply from the PC for ${silentMs} ms.")
                    }
                    sendLine(out, """{"t":"ping"}""")
                }
            }
            launch {
                // UDP RTT: PING now, PONG echoes the stamp back.
                while (isActive) {
                    val sent = SystemClock.elapsedRealtime()
                    if (pinger.pingAndWait(sent, Tunables.RTT_TIMEOUT_MS) != null && isActive) {
                        val rtt = (SystemClock.elapsedRealtime() - sent).toInt().coerceAtLeast(0)
                        _state.value = ConnState.Connected(pcName, rtt)
                    }
                    delay(Tunables.RTT_INTERVAL_MS)
                }
            }
            // The reader owns this coroutine: when it ends, the children are cancelled.
            while (true) {
                val message = readJson(reader) ?: throw IOException("The PC closed the connection.")
                lastRx = SystemClock.elapsedRealtime()
                when (message.optString("t")) {
                    "ping" -> sendLine(out, """{"t":"pong"}""")
                    "pong" -> Unit
                    "denied" -> throw IOException(
                        message.optString("reason").ifBlank { "The PC closed the connection." }
                    )
                }
            }
        }
    }

    // --- helpers ---
    private fun hello(pin: String, device: String): String {
        val message = JSONObject()
        message.put("t", "hello")
        message.put("proto", Protocol.PROTO_VERSION)
        message.put("pin", pin)
        message.put("device", device)
        return message.toString()
    }

    private fun readJson(reader: BufferedReader): JSONObject? {
        while (true) {
            val line = reader.readLine() ?: return null
            if (line.isBlank()) continue
            val parsed = runCatching { JSONObject(line) }.getOrNull()
            if (parsed != null) return parsed
        }
    }

    private fun sendLine(out: OutputStream, json: String) {
        out.write(json.toByteArray(Charsets.UTF_8))
        out.write('\n'.code)
        out.flush()
    }

    private fun closeQuietly() {
        udp?.close()
        udp = null
        try {
            socket?.close()
        } catch (_: IOException) {
            // Already closed.
        }
        socket = null
    }

    private fun describe(exc: Exception): String = when (exc) {
        is SocketTimeoutException ->
            "The PC did not answer in time. Is the server running and the IP correct?"
        is UnknownHostException ->
            "That IP address could not be found. Copy the LAN IP from the server window."
        is ConnectException ->
            "The PC refused the connection. Check the IP and allow Python in the Windows firewall."
        is SocketException ->
            "The connection was lost."
        else ->
            exc.message ?: exc.javaClass.simpleName
    }
}
