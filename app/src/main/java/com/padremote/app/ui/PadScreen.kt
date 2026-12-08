package com.padremote.app.ui

import android.view.WindowManager
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.padremote.app.input.TouchpadView
import com.padremote.app.net.ConnectionHolder
import com.padremote.app.net.NetworkBinder

/**
 * The Pad (Section 7.1, M3): a large trackpad that moves the PC cursor.
 *
 * (C-13) The sender, keepalive and locks now belong to the process-level
 * ConnectionHolder/ConnectionService, not to this screen, so leaving the app or locking
 * the phone no longer disconnects. This screen only supplies raw touch travel and keeps
 * the best-effort network binding (C-06).
 */
@Composable
fun PadScreen(modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val activity = remember(context) { context.findActivity() }

    DisposableEffect(Unit) {
        val window = activity?.window
        window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        onDispose { window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
    }

    // Binding is best-effort (C-06) and stays for as long as the Pad screen is composed.
    DisposableEffect(Unit) {
        val binder = NetworkBinder(context.applicationContext)
        binder.start()
        onDispose { binder.stop() }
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
                    accumulator = ConnectionHolder.touch
                    onTouchDown = { ConnectionHolder.onPadTouchDown() }
                }
            },
            modifier = Modifier.fillMaxSize(),
        )
    }
}
