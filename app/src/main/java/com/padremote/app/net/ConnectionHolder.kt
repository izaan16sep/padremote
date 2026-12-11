package com.padremote.app.net

import android.content.Context
import android.content.Intent
import android.os.SystemClock
import com.padremote.app.Tunables
import com.padremote.app.Tuning
import com.padremote.app.data.PairedPc
import com.padremote.app.data.PairedPcStore
import com.padremote.app.data.SettingsStore
import com.padremote.app.input.KeyAction
import com.padremote.app.input.ScrollAccumulator
import com.padremote.app.input.SenderThread
import com.padremote.app.input.TouchAccumulator
import com.padremote.app.pc.PendingPower
import com.padremote.app.pc.PowerAction
import com.padremote.app.perf.AppVisibility
import com.padremote.app.service.ConnectionService
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/**
 * Process-level owner of the session (C-13). The ViewModel and the foreground service
 * share it, so swiping the Activity away from recent apps does not disconnect while the
 * service runs and the sender/keepalive keep flowing in the background or while locked.
 *
 * M7 adds pairing memory and auto-reconnect: a session authenticated with the saved
 * token retries by itself with backoff (about 1 s growing to 5 s), tries the last known
 * IP first and then NSD, and keeps the foreground service and performance locks running
 * through the whole retry loop. Only a tap on Disconnect, or a token the PC no longer
 * accepts, stops it.
 */
object ConnectionHolder {
    private val client = ControlClient()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var appContext: Context? = null
    private var watching = false
    private var lastState: ConnState? = null

    @Volatile
    private var sender: SenderThread? = null

    /** Raw finger travel from the pad; the sender reads it for as long as the session lives. */
    val touch = TouchAccumulator()

    /** Two-finger scroll travel in dp (M4); the sender converts it to wheel units per tick. */
    val scroll = ScrollAccumulator()

    val state: StateFlow<ConnState> = client.state
    val error: StateFlow<String?> = client.error

    /** M7: the PC refused the saved token; the UI opens the pairing screen. */
    val pairingRequired: StateFlow<Boolean> = client.pairingRequired

    /** M6: latest CPU/GPU/RAM from the PC (only flows while the PC tab is visible). */
    val stats = client.stats

    /** M8: latest Windows media state for the Now tab and lock-screen notification. */
    val nowPlaying = client.nowPlaying

    /** M9: app IDs and names configured by the PC. */
    val apps = client.apps
    val deskScenes = client.deskScenes
    val deskToggles = client.deskToggles
    val deskTools = client.deskTools
    val deskWallpapers = client.deskWallpapers
    val deskMessage = client.deskMessage
    val deskClipboardText = client.deskClipboardText
    val deskMacros = client.deskMacros
    val deskMonitors = client.deskMonitors
    val deskAudioApps = client.deskAudioApps
    val deskAudioOutputs = client.deskAudioOutputs
    val deskThumbnails = client.deskThumbnails

    private val _pending = MutableStateFlow<PendingPower?>(null)

    /** M6: the Restart or Shutdown the PC is counting down, for the Cancel banner. */
    val pendingPower: StateFlow<PendingPower?> = _pending.asStateFlow()

    @Volatile
    private var statsWanted = false

    // --- M7 reconnect state ---
    private var retryJob: Job? = null

    /** True only after the user taps Disconnect; it stops every automatic retry. */
    @Volatile
    private var userStopped = false

    /** True once this process has started a session, so launch auto-connect runs once. */
    @Volatile
    private var launchStarted = false

    private var lastHost = ""
    private var lastPort = Tunables.TCP_PORT
    private var lastFingerprint = ""
    private var lastDevice = "android"
    private var nowScreenVisible = false
    @Volatile
    private var lockScreenMediaEnabled = true

    /** Call once from MainActivity (and only then): the holder needs an application context. */
    fun attach(context: Context) {
        appContext = context.applicationContext
        if (watching) return
        watching = true
        scope.launch {
            client.state.collect { onState(it) }
        }
        scope.launch {
            PairedPcStore.paired.collect { onPaired(it) }
        }
        scope.launch {
            SettingsStore.lockScreenMedia.collect {
                lockScreenMediaEnabled = it
                syncNowSubscription()
            }
        }
    }

    /** Manual pairing: the user typed an IP and PIN, or scanned a QR code. */
    fun connect(
        host: String,
        pin: String,
        port: Int = Tunables.TCP_PORT,
        device: String,
        fingerprint: String,
    ) {
        val credential = PairingLogic.credential(null, pin) ?: return
        val cleanFingerprint = PairingLogic.normalizeFingerprint(fingerprint) ?: return
        userStopped = false
        launchStarted = true
        retryJob?.cancel()
        lastHost = host.trim()
        lastPort = port
        lastFingerprint = cleanFingerprint
        lastDevice = device
        client.connect(
            scope, lastHost, port, credential, device, lastFingerprint, retry = false,
        )
    }

    fun disconnect() {
        userStopped = true
        launchStarted = true
        retryJob?.cancel()
        releaseButtons()
        cancelFling()
        client.disconnect()
    }

    /** The session's single UDP socket (C-07), available once `welcome` has arrived. */
    fun udpLink(): UdpSender? = client.udpLink

    fun updateRtt(rttMs: Int) = client.updateRtt(rttMs)

    fun onPadTouchDown() {
        sender?.unparkSender()
    }

    /** M4: press/release from the Left/Right buttons or the gesture engine. */
    fun sendButton(button: Char, down: Boolean) = client.sendButton(button, down)

    /** M6: the PC tab appeared or left. Stats are only requested while it is visible. */
    fun setStatsVisible(visible: Boolean) {
        statsWanted = visible
        client.sendStatsSubscription(visible && AppVisibility.foreground)
    }

    /** M6: send a power intent. Returns false when there is no live session. */
    fun sendPower(action: PowerAction): Boolean {
        if (state.value !is ConnState.Connected) return false
        client.sendPower(action.wire)
        if (action.hasCountdown) {
            _pending.value = PendingPower(action, SystemClock.elapsedRealtime())
        }
        return true
    }

    /** M8: control the PC player from the Now tab or the lock-screen media controls. */
    fun sendMediaAction(action: String, positionMs: Long? = null) =
        client.sendMediaAction(action, positionMs)

    fun sendMediaVolume(volume: Int) = client.sendMediaVolume(volume)

    /** M9: launch a PC-configured app by ID only. */
    fun launchApp(id: String) = client.sendApp(id)

    /** M23: server-owned Desktop scene, toggle, tool and wallpaper intents. */
    fun sendDesk(action: String, id: String? = null, value: Boolean? = null) =
        client.sendDesk(action, id, value)

    fun sendDeskNumber(action: String, id: String, value: Int) =
        client.sendDesk(action, id, number = value)

    fun wakePc(macAddress: String) {
        scope.launch(Dispatchers.IO) {
            val sent = WakeOnLan.send(macAddress)
            client.setDeskMessage(
                if (sent) "Wake-on-LAN packet sent" else "Could not send wake packet",
            )
        }
    }

    /** M8: position updates are useful while Now or the lock-screen media notice is shown. */
    fun setNowVisible(visible: Boolean) {
        nowScreenVisible = visible
        syncNowSubscription()
    }

    /** M6: abort a pending Restart or Shutdown on the PC and clear the banner. */
    fun cancelPower() {
        client.sendPower("cancel")
        _pending.value = null
    }

    /** Called by the banner when the countdown has run out. */
    fun clearPending() {
        _pending.value = null
    }

    /** M5: one key tap or one piece of typed text, queued in order with the button lines. */
    fun sendKey(action: KeyAction) = client.queueLine(action.toLine())

    /** M4: fling velocity from the engine is dp per sender tick; convert to wheel units. */
    fun startFling(vxDpPerTick: Float, vyDpPerTick: Float) {
        val thread = sender ?: return
        val sign = if (Tuning.naturalScroll) 1f else -1f
        val scale = Tunables.SCROLL_UNITS_PER_DP * Tuning.scrollMultiplier * sign
        thread.startFling(vxDpPerTick * scale, vyDpPerTick * scale)
    }

    /** Any new touch cancels inertia instantly (Section 5.4). */
    fun cancelFling() {
        sender?.cancelFling()
    }

    /**
     * Safety (M4): let go of every button the phone may still be holding. Sent on pause,
     * when leaving the Pad screen and on disconnect; the server also releases on a real
     * disconnect or timeout, so a lost link cannot leave a button down.
     */
    fun releaseButtons() {
        client.sendButton('l', false)
        client.sendButton('r', false)
        client.sendButton('m', false)
    }

    /**
     * ON_START / ON_STOP (C-13): tell the PC which timeout to use and switch the
     * keepalive rate. With PERFORMANCE_MODE on nothing is stopped; with it off the old
     * C-12 battery-first behaviour stops and restarts the sender.
     */
    fun setForeground(value: Boolean) {
        AppVisibility.setForeground(value)
        if (!value) releaseButtons()
        client.sendMode(background = !value)
        // M6: no stats while the app is hidden; resume them when it returns to the PC tab.
        if (statsWanted) client.sendStatsSubscription(value)
        if (!Tunables.PERFORMANCE_MODE) {
            if (value) startSender() else stopSender()
        }
    }

    // --- M7: launch, retry and saved pairing ---
    private fun onPaired(paired: PairedPc?) {
        if (userStopped || launchStarted) return
        if (paired == null || !paired.canReconnect) return
        // Launch: try the last known IP first (faster; mDNS is sometimes blocked).
        launchStarted = true
        lastDevice = "android"
        lastPort = paired.port
        connectWithToken(paired, retry = false)
    }

    private fun onState(state: ConnState) {
        val previous = lastState
        lastState = state
        when (state) {
            is ConnState.Connected -> {
                if (previous !is ConnState.Connected) {
                    retryJob?.cancel()
                    retryJob = null
                    userStopped = false
                    launchStarted = true
                    savePaired(state.pcName)
                    startSender()
                    startService(state.pcName)
                    if (statsWanted && AppVisibility.foreground) client.sendStatsSubscription(true)
                    syncNowSubscription()
                }
            }

            is ConnState.Reconnecting -> {
                // The link is gone: never leave a button or a fling behind. The server
                // releases too, on its own disconnect/timeout.
                if (previous is ConnState.Connected || previous is ConnState.Reconnecting) {
                    releaseButtons()
                    cancelFling()
                    stopSender()
                }
                scheduleRetry(state.attempt)
            }

            is ConnState.Disconnected -> {
                if (previous is ConnState.Connected || previous is ConnState.Reconnecting) {
                    releaseButtons()
                    cancelFling()
                    stopSender()
                }
                if (client.pairingRequired.value) {
                    // Wrong or revoked token: stop retrying and ask for a new pairing.
                    retryJob?.cancel()
                    retryJob = null
                    PairedPcStore.clearToken()
                }
            }

            is ConnState.Connecting -> {
                // A manual (re)connect while a session was live also drops that session:
                // its UDP socket is already closed by ControlClient, so stop the sender
                // now or the next Connected would find a stale sender and send nothing.
                if (previous is ConnState.Connected || previous is ConnState.Reconnecting) {
                    releaseButtons()
                    cancelFling()
                    stopSender()
                }
            }
        }
    }

    private fun savePaired(pcName: String) {
        val token = client.issuedToken.value ?: PairedPcStore.paired.value?.token
        if (token.isNullOrBlank() || lastHost.isBlank()) return
        PairedPcStore.save(
            pcName,
            lastHost,
            lastPort,
            token,
            lastFingerprint,
            client.wakeMacs.value.ifEmpty {
                PairedPcStore.paired.value?.wakeMacs.orEmpty()
            },
        )
    }

    private fun syncNowSubscription() {
        client.sendNowSubscription(nowScreenVisible || lockScreenMediaEnabled)
    }

    private fun connectWithToken(
        paired: PairedPc,
        retry: Boolean,
        host: String = paired.lastIp,
        port: Int = paired.port,
    ) {
        val credential = PairingLogic.credential(paired.token, null) ?: return
        if (host.isBlank()) return
        val fingerprint = PairingLogic.normalizeFingerprint(paired.fingerprint) ?: return
        lastHost = host
        lastPort = port
        lastFingerprint = fingerprint
        client.connect(
            scope,
            host,
            port,
            credential,
            lastDevice,
            fingerprint,
            retry = retry,
            pcNameHint = paired.pcName,
        )
    }

    private fun scheduleRetry(attempt: Int) {
        if (retryJob?.isActive == true) return
        val paired = PairedPcStore.paired.value
        val hasToken = !paired?.token.isNullOrBlank()
        if (!ReconnectLogic.shouldRetry(hasToken, userStopped, client.pairingRequired.value)) return

        val waitMs = ReconnectLogic.delayMs(attempt)
        retryJob = scope.launch {
            delay(waitMs)
            if (userStopped) return@launch
            val latest = PairedPcStore.paired.value ?: return@launch
            if (!ReconnectLogic.shouldRetry(
                    !latest.token.isNullOrBlank(),
                    userStopped,
                    client.pairingRequired.value,
                )
            ) {
                return@launch
            }
            var host = latest.lastIp
            var port = latest.port
            if (ReconnectLogic.useDiscovery(attempt)) {
                val found = appContext?.let { Discovery(it).findPc() }
                if (found != null) {
                    host = found.host
                    port = found.port
                    PairedPcStore.updateLastIp(found.host, found.port)
                }
            }
            connectWithToken(latest, retry = true, host = host, port = port)
        }
    }

    private fun startSender() {
        if (sender != null) return
        val udp = client.udpLink ?: return
        val density = appContext?.resources?.displayMetrics?.density ?: 0f
        touch.clear()
        touch.markLift()
        scroll.clear()
        scroll.reset()
        sender = SenderThread(udp, touch, scroll, density) { ms -> client.updateRtt(ms) }.also {
            it.start()
        }
    }

    private fun stopSender() {
        val thread = sender
        sender = null
        thread?.cancelFling()
        thread?.stopSender()
        try {
            thread?.join(SENDER_JOIN_MS)
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
        }
        touch.clear()
        touch.markLift()
        scroll.clear()
        scroll.reset()
    }

    private fun startService(pcName: String) {
        val context = appContext ?: return
        val intent = Intent(context, ConnectionService::class.java)
            .setAction(ConnectionService.ACTION_START)
            .putExtra(ConnectionService.EXTRA_PC_NAME, pcName)
        try {
            context.startForegroundService(intent)
        } catch (_: Exception) {
            // Background start restriction: the session still works without the service.
        }
    }

    private const val SENDER_JOIN_MS = 100L
}
