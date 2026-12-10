package com.padremote.app.net

import android.content.Context
import android.content.Intent
import android.os.SystemClock
import com.padremote.app.Tunables
import com.padremote.app.Tuning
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
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/**
 * Process-level owner of the session (C-13). The ViewModel and the foreground service
 * share it, so swiping the Activity away from recent apps does not disconnect while the
 * service runs and the sender/keepalive keep flowing in the background or while locked.
 *
 * It owns the ControlClient (TCP session and UDP socket) and the sender thread. Starting
 * and stopping follow the session state, not the Pad screen. The pairing flow is
 * unchanged: the ViewModel still forwards the IP and PIN.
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

    /** M6: latest CPU/GPU/RAM from the PC (only flows while the PC tab is visible). */
    val stats = client.stats

    private val _pending = MutableStateFlow<PendingPower?>(null)

    /** M6: the Restart or Shutdown the PC is counting down, for the Cancel banner. */
    val pendingPower: StateFlow<PendingPower?> = _pending.asStateFlow()

    @Volatile
    private var statsWanted = false

    /** Call once from MainActivity (and only then): the holder needs an application context. */
    fun attach(context: Context) {
        appContext = context.applicationContext
        if (watching) return
        watching = true
        scope.launch {
            client.state.collect { onState(it) }
        }
    }

    fun connect(host: String, pin: String, device: String) {
        client.connect(scope, host, Tunables.TCP_PORT, pin, device)
    }

    fun disconnect() {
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

    private fun onState(state: ConnState) {
        val previous = lastState
        lastState = state
        // RTT updates re-emit Connected every 250 ms; only act on real transitions.
        if (state is ConnState.Connected) {
            if (previous !is ConnState.Connected) {
                startSender()
                startService(state.pcName)
                if (statsWanted && AppVisibility.foreground) client.sendStatsSubscription(true)
            }
            return
        }
        if (previous is ConnState.Connected) {
            releaseButtons()
            cancelFling()
            stopSender()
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
