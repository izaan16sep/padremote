package com.padremote.app.net

import android.os.SystemClock
import com.padremote.app.Tunables
import com.padremote.app.pc.PcStats
import com.padremote.app.perf.AppVisibility
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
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
 * TCP control channel (PLAN.md Section 4.2, M2): hello/welcome and the 2 s heartbeat.
 * It also opens the session's one UDP socket (C-07); the sender thread drives MOVE,
 * SCROLL and PING on it. All socket calls run on the IO dispatcher, never on the main
 * thread (rule 6).
 */
class ControlClient {
    private val _state = MutableStateFlow<ConnState>(ConnState.Disconnected())
    val state: StateFlow<ConnState> = _state.asStateFlow()

    private val _error = MutableStateFlow<String?>(null)
    val error: StateFlow<String?> = _error.asStateFlow()

    private val _stats = MutableStateFlow<PcStats?>(null)

    /** M6: the latest `stats` line from the PC; null when none has arrived or the link is down. */
    val stats: StateFlow<PcStats?> = _stats.asStateFlow()

    private var job: Job? = null
    private var socket: Socket? = null

    /** Set once the session is live, cleared on close (C-13 `bg` / `fg` messages). */
    @Volatile
    private var output: OutputStream? = null

    /**
     * M4: button and mode lines are queued and written by one coroutine, so a tap's
     * down/up pair can never be reordered by coroutine scheduling. UI threads only
     * `trySend`; no socket call ever runs on the main thread (rule 6).
     */
    private val outQueue = Channel<String>(Channel.UNLIMITED)

    private val writeLock = Any()

    /** The session's one UDP socket, opened after `welcome` and owned by the sender thread. */
    @Volatile
    private var link: UdpSender? = null

    val udpLink: UdpSender? get() = link

    /** Called from the sender thread at most 4 times a second (C-12), so the pill stays live. */
    fun updateRtt(rttMs: Int) {
        val current = _state.value
        if (current is ConnState.Connected) {
            _state.value = ConnState.Connected(current.pcName, rttMs)
        }
    }

    fun connect(scope: CoroutineScope, host: String, port: Int, pin: String, device: String) {
        disconnect()
        drainQueue()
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

    /**
     * C-13: tell the PC when the app goes to the background or comes back, so it can use
     * the long background timeout. Queued for the single writer coroutine (rule 6).
     */
    fun sendMode(background: Boolean) {
        if (output == null) return
        outQueue.trySend(if (background) BG_LINE else FG_LINE)
    }

    /**
     * M4: press or release a mouse button ('l', 'r', 'm'). The line is queued behind any
     * earlier button line, so a tap's down/up pair is always delivered in order.
     */
    fun sendButton(button: Char, down: Boolean) {
        if (output == null) return
        val state = if (down) "down" else "up"
        outQueue.trySend("""{"t":"btn","b":"$button","s":"$state"}""")
    }

    /**
     * M5 (and later PC-tab messages): queue one finished JSON line behind every earlier
     * line, so typed text, Backspace and Enter reach the PC in the order they were made.
     * Nothing is queued while there is no live session. The line is never logged.
     */
    fun queueLine(line: String) {
        if (output == null) return
        outQueue.trySend(line)
    }

    /** M6: ask the PC to send (or stop sending) `stats` once a second. */
    fun sendStatsSubscription(on: Boolean) = queueLine("""{"t":"sub","stats":$on}""")

    /** M6: one power intent (lock/sleep/restart/shutdown/cancel). Names come from an enum. */
    fun sendPower(action: String) = queueLine("""{"t":"power","a":"$action"}""")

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
        // C-07: one socket and one seq for MOVE and PING; the sender thread drives it.
        link = UdpSender(host, welcome.optInt("udp_port", Tunables.UDP_PORT), session)
        sock.soTimeout = 0
        output = out
        // The user may have backgrounded the app while the handshake was in flight.
        if (!AppVisibility.foreground) sendLine(out, BG_LINE)

        var lastRx = SystemClock.elapsedRealtime()
        coroutineContext.ensureActive()   // the user may have cancelled during the handshake
        _state.value = ConnState.Connected(pcName, null)

        coroutineScope {
            launch {
                // M4: one writer for every queued button/mode line, in FIFO order.
                for (line in outQueue) {
                    try {
                        sendLine(out, line)
                    } catch (_: Exception) {
                        return@launch
                    }
                }
            }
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
            // The reader owns this coroutine: when it ends, the children are cancelled.
            while (true) {
                val message = readJson(reader) ?: throw IOException("The PC closed the connection.")
                lastRx = SystemClock.elapsedRealtime()
                when (message.optString("t")) {
                    "ping" -> sendLine(out, """{"t":"pong"}""")
                    "pong" -> Unit
                    "stats" -> _stats.value = PcStats(
                        percent(message, "cpu"),
                        percent(message, "gpu"),
                        percent(message, "ram"),
                    )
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

    /** A 0..100 value, or null when the PC sent null or nothing (shown as "--"). */
    private fun percent(message: JSONObject, name: String): Int? {
        if (!message.has(name) || message.isNull(name)) return null
        return message.optInt(name, -1).takeIf { it in 0..100 }
    }

    private fun sendLine(out: OutputStream, json: String) {
        synchronized(writeLock) {
            out.write(json.toByteArray(Charsets.UTF_8))
            out.write('\n'.code)
            out.flush()
        }
    }

    private fun closeQuietly() {
        output = null
        _stats.value = null
        link?.close()
        link = null
        try {
            socket?.close()
        } catch (_: IOException) {
            // Already closed.
        }
        socket = null
    }

    /** Drops lines left over from a previous session so they cannot leak into a new one. */
    private fun drainQueue() {
        while (outQueue.tryReceive().isSuccess) {
            // Nothing to do: the line belonged to the closed session.
        }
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

    private companion object {
        const val BG_LINE = """{"t":"bg"}"""
        const val FG_LINE = """{"t":"fg"}"""
    }
}
