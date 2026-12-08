package com.padremote.app.ui

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.view.WindowManager
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.LifecycleOwner
import com.padremote.app.input.SenderThread
import com.padremote.app.input.TouchAccumulator
import com.padremote.app.input.TouchpadView
import com.padremote.app.net.ConnState
import com.padremote.app.net.NetworkBinder
import com.padremote.app.net.WifiLock

/**
 * The Pad (Section 7.1, M3): a large trackpad that moves the PC cursor.
 * Owns the sender thread for as long as it is on screen and the Activity is started,
 * plus the Wi-Fi lock, the best-effort network binding (C-06) and the screen-on flag.
 *
 * (C-12) ON_STOP (app backgrounded or screen off) stops the sender, the keepalive and
 * the Wi-Fi lock; ON_START brings them back.
 */
@Composable
fun PadScreen(viewModel: ConnectionViewModel, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val density = LocalDensity.current.density
    val connected = viewModel.state.collectAsState().value is ConnState.Connected
    val touch = remember { TouchAccumulator() }
    val sender = remember { mutableStateOf<SenderThread?>(null) }

    val activity = remember(context) { context.findActivity() }
    val lifecycleOwner = activity as? LifecycleOwner
    val startedState = remember(lifecycleOwner) {
        mutableStateOf(
            lifecycleOwner?.lifecycle?.currentState?.isAtLeast(Lifecycle.State.STARTED) != false
        )
    }

    DisposableEffect(lifecycleOwner) {
        val owner = lifecycleOwner
        if (owner == null) {
            startedState.value = true
            onDispose { }
        } else {
            val observer = LifecycleEventObserver { _, event ->
                when (event) {
                    Lifecycle.Event.ON_START -> startedState.value = true
                    Lifecycle.Event.ON_STOP -> startedState.value = false
                    else -> Unit
                }
            }
            owner.lifecycle.addObserver(observer)
            onDispose { owner.lifecycle.removeObserver(observer) }
        }
    }

    val started = startedState.value
    val active = started && connected

    DisposableEffect(Unit) {
        val window = activity?.window
        window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        onDispose { window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
    }

    // Binding is best-effort (C-06) and stays for as long as the Pad screen is composed.
    // It is started before a session exists and is not restarted on ON_START, so it never
    // binds an already-live session.
    DisposableEffect(Unit) {
        val binder = NetworkBinder(context.applicationContext)
        binder.start()
        onDispose { binder.stop() }
    }

    // Low-latency Wi-Fi lock only while the Pad is visible, started and connected (C-12).
    DisposableEffect(active) {
        val wifi = WifiLock(context.applicationContext)
        if (active) wifi.acquire()
        onDispose { wifi.release() }
    }

    DisposableEffect(connected, density, started) {
        val link = if (active) viewModel.udpLink() else null
        val thread = link?.let { udp ->
            resetTouch(touch)
            SenderThread(udp, touch, density) { ms -> viewModel.onRtt(ms) }.also { it.start() }
        }
        sender.value = thread
        onDispose {
            thread?.stopSender()
            resetTouch(touch)
            if (sender.value === thread) sender.value = null
        }
    }

    Box(
        modifier
            .fillMaxSize()
            .padding(16.dp)
            .clip(RoundedCornerShape(28.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant),
    ) {
        AndroidView(
            factory = { ctx ->
                TouchpadView(ctx).apply {
                    accumulator = touch
                    onTouchDown = { sender.value?.unparkSender() }
                }
            },
            modifier = Modifier.fillMaxSize(),
        )
    }
}

/** Drops any half-finished gesture so a restarted sender starts from a clean state. */
private fun resetTouch(touch: TouchAccumulator) {
    touch.clear()
    touch.markLift()
}

private fun Context.findActivity(): Activity? {
    var current: Context? = this
    while (current is ContextWrapper) {
        if (current is Activity) return current
        current = current.baseContext
    }
    return null
}
