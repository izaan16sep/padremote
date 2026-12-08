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
import com.padremote.app.input.SenderThread
import com.padremote.app.input.TouchAccumulator
import com.padremote.app.input.TouchpadView
import com.padremote.app.net.ConnState
import com.padremote.app.net.NetworkBinder
import com.padremote.app.net.WifiLock

/**
 * The Pad (Section 7.1, M3): a large trackpad that moves the PC cursor.
 * Owns the sender thread for as long as it is on screen, plus the Wi-Fi lock, the
 * best-effort network binding (C-06) and the screen-on flag.
 */
@Composable
fun PadScreen(viewModel: ConnectionViewModel, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val density = LocalDensity.current.density
    val connected = viewModel.state.collectAsState().value is ConnState.Connected
    val touch = remember { TouchAccumulator() }
    val sender = remember { mutableStateOf<SenderThread?>(null) }

    DisposableEffect(Unit) {
        val window = context.findActivity()?.window
        window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val wifi = WifiLock(context.applicationContext)
        val binder = NetworkBinder(context.applicationContext)
        wifi.acquire()
        binder.start()
        onDispose {
            sender.value?.stopSender()
            sender.value = null
            binder.stop()
            wifi.release()
            window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }
    }

    DisposableEffect(connected, density) {
        val link = if (connected) viewModel.udpLink() else null
        val thread = link?.let { udp ->
            touch.clear()
            SenderThread(udp, touch, density) { ms -> viewModel.onRtt(ms) }.also { it.start() }
        }
        sender.value = thread
        onDispose {
            thread?.stopSender()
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

private fun Context.findActivity(): Activity? {
    var current: Context? = this
    while (current is ContextWrapper) {
        if (current is Activity) return current
        current = current.baseContext
    }
    return null
}
