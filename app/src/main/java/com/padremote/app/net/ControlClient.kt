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

data class RemoteApp(val id: String, val name: String)

/**
 * TCP control channel (PLAN.md Section 4.2). M2 added hello/welcome and the heartbeat;
 * M7 sends a token from an earlier pairing (or the PIN as a fallback), receives a new
 * token in `welcome`, and reports a rejected token so the UI can open the pairing screen.
 * It also opens the session's one UDP socket (C-07); the sender thread drives MOVE,
 * SCROLL and PING on it. All socket calls run on the IO dispatcher (rule 6).
 */
class ControlClient {
    private val _state = MutableStateFlow<ConnState>(ConnState.Disconnected())
    val state: StateFlow<ConnState> = _state.asStateFlow()

    private val _error = MutableStateFlow<String?>(null)
    val error: StateFlow<String?> = _error.asStateFlow()

    private val _stats = MutableStateFlow<PcStats?>(null)

    /** M6: the latest `stats` line from the PC; null when none has arrived or the link is down. */
    val stats: StateFlow<PcStats?> = _stats.asStateFlow()

    private val _nowPlaying = MutableStateFlow(NowLogic.empty)

    /** M8: latest media session data from the PC. */
    val nowPlaying: StateFlow<NowPlaying> = _nowPlaying.asStateFlow()

    private val _apps = MutableStateFlow<List<RemoteApp>>(emptyList())

    /** M9: display-only app IDs and names from the PC's own configuration. */
    val apps: StateFlow<List<RemoteApp>> = _apps.asStateFlow()

    private val _issuedToken = MutableStateFlow<String?>(null)

    /** M7: the token in this `welcome`, present only after a successful PIN pairing. */
    val issuedToken: StateFlow<String?> = _issuedToken.asStateFlow()

    private val _pairingRequired = MutableStateFlow(false)

    /** M7: the PC refused our token (wrong or forgotten). Show the pairing screen. */
    val pairingRequired: StateFlow<Boolean> = _pairingRequired.asStateFlow()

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

    // M7: retry state. `attempt` grows on every failed connection and drives the backoff.
    // The session coroutine (IO) writes these and the retry loop (main) reads them.
    @Volatile
    private var attempt = 0

    @Volatile
    private var retryOnDrop = false

    @Volatile
    private var activePcName: String? = null

    /** Called from the sender thread at most 4 times a second (C-12), so the pill stays live. */
    fun updateRtt(rttMs: Int) {
        val current = _state.value
        if (current is ConnState.Connected) {
            _state.value = ConnState.Connected(current.pcName, rttMs)
        }
    }

    /**
     * Start one connection attempt. [retry] keeps the pill amber as "Reconnecting" and
     * continues the attempt counter; a manual connect starts a fresh attempt.
     */
    fun connect(
        scope: CoroutineScope,
        host: String,
        port: Int,
        credential: Credential,
        device: String,
        retry: Boolean = false,
        pcNameHint: String? = null,
    ) {
        cancelSession()
        drainQueue()
        _error.value = null
        _issuedToken.value = null
        if (!retry) {
            attempt = 0
            _pairingRequired.value = false
        }
        retryOnDrop = credential is Credential.Token
        activePcName = pcNameHint?.takeIf { it.isNotBlank() }
        _state.value = if (retry) {
            ConnState.Reconnecting(activePcName ?: "PC", attempt)
        } else {
            ConnState.Connecting
        }
        // Created here, on the calling thread, so `cancelSession()` always sees the socket
        // that belongs to the attempt it is cancelling.
        val sock = Socket()
        socket = sock
        job = scope.launch(Dispatchers.IO) {
            try {
                runSession(sock, host.trim(), port, credential, device)
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (exc: Exception) {
                if (isActive) {
                    _error.value = describe(exc)
                    _state.value = if (retryOnDrop && !_pairingRequired.value) {
                        attempt += 1
                        ConnState.Reconnecting(activePcName ?: "PC", attempt)
                    } else {
                        ConnState.Disconnected()
                    }
                }
            } finally {
                closeQuietly(sock)
            }
        }
    }

    fun disconnect() {
        cancelSession()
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

    /** M8: subscribe to playback-position updates while Now or its lock-screen notice is shown. */
    fun sendNowSubscription(on: Boolean) = queueLine("""{"t":"sub","now":$on}""")

    /** M8: send one fixed media control action (seek uses position milliseconds). */
    fun sendMediaAction(action: String, positionMs: Long? = null) {
        val message = JSONObject().put("t", "media").put("a", action)
        if (positionMs != null) message.put("pos", positionMs.coerceAtLeast(0L))
        queueLine(message.toString())
    }

    /** M8: set the PC's master volume to a whole-number percent. */
    fun sendMediaVolume(volume: Int) {
        queueLine(JSONObject().put("t", "media").put("vol", volume.coerceIn(0, 100)).toString())
    }

    /** M9: only the configured app ID crosses the wire; the target stays on the PC. */
    fun sendApp(id: String) {
        if (id.isBlank()) return
        queueLine(JSONObject().put("t", "app").put("id", id).toString())
    }

    // --- session ---
    /**
     * Runs one live session on [sock]. The socket is passed in and closed through the
     * local reference, so a late `finally` from an old attempt can never close the socket
     * of a newer attempt (the retry loop would otherwise race itself).
     */
    private suspend fun runSession(
        sock: Socket,
        host: String,
        port: Int,
        credential: Credential,
        device: String,
    ) {
        sock.connect(InetSocketAddress(host, port), Tunables.CONNECT_TIMEOUT_MS)
        sock.tcpNoDelay = true
        // Bounded handshake only; cleared once the session is live.
        sock.soTimeout = Tunables.CONNECT_TIMEOUT_MS

        val out = sock.getOutputStream()
        val reader = BufferedReader(InputStreamReader(sock.getInputStream(), Charsets.UTF_8))

        sendLine(out, hello(credential, device))
        val welcome = readJson(reader) ?: throw IOException("The PC closed the connection before saying welcome.")
        when (welcome.optString("t")) {
            "denied" -> {
                _error.value = welcome.optString("reason").ifBlank { "The PC refused the connection." }
                // Only a token can be rejected in a way that needs a new pairing. A wrong
                // PIN just stays on the pairing screen with its message.
                _pairingRequired.value = credential is Credential.Token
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
        activePcName = pcName
        val newToken = welcome.optString("token").takeIf { it.isNotBlank() }
        if (newToken != null) {
            _issuedToken.value = newToken
            retryOnDrop = true
        }
        // C-07: one socket and one seq for MOVE and PING; the sender thread drives it.
        link = UdpSender(host, welcome.optInt("udp_port", Tunables.UDP_PORT), session)
        sock.soTimeout = 0
        output = out
        _nowPlaying.value = NowLogic.empty
        // The user may have backgrounded the app while the handshake was in flight.
        if (!AppVisibility.foreground) sendLine(out, BG_LINE)

        var lastRx = SystemClock.elapsedRealtime()
        coroutineContext.ensureActive()   // the user may have cancelled during the handshake
        attempt = 0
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
                        closeQuietly(sock)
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
                    "now" -> {
                        val current = _nowPlaying.value
                        _nowPlaying.value = NowLogic.update(
                            current = current,
                            title = message.optString("title", current.title),
                            artist = message.optString("artist", current.artist),
                            status = message.optString("status", current.status),
                            positionMs = message.optLong("pos", current.positionMs),
                            durationMs = message.optLong("dur", current.durationMs),
                            volumePresent = message.has("vol"),
                            volume = if (message.has("vol") && !message.isNull("vol")) {
                                message.optInt("vol", 0)
                            } else {
                                null
                            },
                            artPresent = message.has("art"),
                            artBase64 = if (message.has("art") && !message.isNull("art")) {
                                message.optString("art").takeIf { it.isNotBlank() }
                            } else {
                                null
                            },
                        )
                    }
                    "apps" -> _apps.value = parseApps(message)
                    "denied" -> throw IOException(
                        message.optString("reason").ifBlank { "The PC closed the connection." }
                    )
                }
            }
        }
    }

    // --- helpers ---
    private fun hello(credential: Credential, device: String): String {
        val message = JSONObject()
        message.put("t", "hello")
        message.put("proto", Protocol.PROTO_VERSION)
        when (credential) {
            is Credential.Token -> message.put("token", credential.value)
            is Credential.Pin -> message.put("pin", credential.value)
        }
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

    private fun parseApps(message: JSONObject): List<RemoteApp> {
        val values = message.optJSONArray("apps") ?: return emptyList()
        return buildList {
            for (index in 0 until values.length()) {
                val value = values.optJSONObject(index) ?: continue
                val id = value.optString("id").takeIf { it.isNotBlank() } ?: continue
                val name = value.optString("name").takeIf { it.isNotBlank() } ?: continue
                if (none { it.id == id }) add(RemoteApp(id, name))
            }
        }
    }

    private fun sendLine(out: OutputStream, json: String) {
        synchronized(writeLock) {
            out.write(json.toByteArray(Charsets.UTF_8))
            out.write('\n'.code)
            out.flush()
        }
    }

    /** Closes the current session without publishing a Disconnected state (used by connect). */
    private fun cancelSession() {
        job?.cancel()
        job = null
        closeQuietly()
    }

    private fun closeQuietly() = closeQuietly(socket)

    /** Closes one session's socket and the things that belonged to it. */
    private fun closeQuietly(sock: Socket?) {
        // A late `finally` from an old attempt must not clear a newer session's output.
        if (sock != null && socket !== sock) {
            try {
                sock.close()
            } catch (_: IOException) {
                // Already closed.
            }
            return
        }
        socket = null
        output = null
        _stats.value = null
        _nowPlaying.value = NowLogic.empty
        _apps.value = emptyList()
        link?.close()
        link = null
        if (sock != null) {
            try {
                sock.close()
            } catch (_: IOException) {
                // Already closed.
            }
        }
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
