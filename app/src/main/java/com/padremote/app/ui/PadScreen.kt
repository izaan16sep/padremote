package com.padremote.app.ui

import android.content.Context
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.padremote.app.input.ModifierState
import com.padremote.app.input.TouchpadView
import com.padremote.app.net.ConnectionHolder
import com.padremote.app.net.NetworkBinder

/**
 * The Pad (Section 7.1, M3/M4): a large trackpad, then the Left and Right buttons.
 *
 * (C-13) The sender, keepalive and locks belong to the process-level
 * ConnectionHolder/ConnectionService, not to this screen, so leaving the app or locking
 * the phone no longer disconnects. This screen supplies raw touch travel, the gesture
 * engine's button/fling callbacks, the best-effort network binding (C-06), and the
 * press-and-hold buttons under the pad.
 */
@Composable
fun PadScreen(
    modifier: Modifier = Modifier,
    belowPadControls: (@Composable () -> Unit)? = null,
) {
    val context = LocalContext.current
    val activity = remember(context) { context.findActivity() }

    // M5: soft keyboard + special-keys bar. Sticky modifiers live only in this UI state:
    // the phone sends taps, never a held key, and the latch is dropped whenever we leave.
    var keyboardOpen by remember { mutableStateOf(false) }
    var mods by remember { mutableStateOf(ModifierState()) }
    val keyboardFocus = remember { FocusRequester() }
    val view = LocalView.current
    val focusManager = LocalFocusManager.current

    // Focusing the hidden field raises the soft keyboard; clearing focus and hiding the
    // window's keyboard closes it. Only stable Compose APIs are used here.
    LaunchedEffect(keyboardOpen, belowPadControls == null) {
        if (belowPadControls == null && keyboardOpen) {
            withFrameNanos { }   // let the field attach before it is asked for focus
            runCatching { keyboardFocus.requestFocus() }
        } else if (belowPadControls == null) {
            focusManager.clearFocus()
            hideSoftKeyboard(view)
        }
    }

    DisposableEffect(Unit) {
        val window = activity?.window
        window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        onDispose { window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
    }

    // Binding is best-effort (C-06) and stays for as long as the Pad screen is composed.
    DisposableEffect(Unit) {
        val binder = NetworkBinder(context.applicationContext)
        binder.start()
        onDispose {
            // M4: leaving the Pad must never leave a button held or a fling running.
            ConnectionHolder.releaseButtons()
            ConnectionHolder.cancelFling()
            binder.stop()
            hideSoftKeyboard(view)
        }
    }

    Column(
        modifier
            .fillMaxSize()
            .imePadding()
            .padding(16.dp),
    ) {
        Box(
            Modifier
                .weight(1f)
                .fillMaxWidth()
                .clip(RoundedCornerShape(28.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant),
        ) {
            AndroidView(
                factory = { ctx ->
                    TouchpadView(ctx).apply {
                        accumulator = ConnectionHolder.touch
                        scrollAccumulator = ConnectionHolder.scroll
                        onTouchDown = { ConnectionHolder.onPadTouchDown() }
                        onButton = { button, down -> ConnectionHolder.sendButton(button, down) }
                        onFling = { vx, vy -> ConnectionHolder.startFling(vx, vy) }
                        onCancelFling = { ConnectionHolder.cancelFling() }
                    }
                },
                modifier = Modifier.fillMaxSize(),
            )
        }

        if (belowPadControls != null) {
            belowPadControls()
        } else if (keyboardOpen) {
            KeyboardCatcher(
                focus = keyboardFocus,
                mods = mods,
                onModsUsed = { mods = ModifierState() },
                onKey = { ConnectionHolder.sendKey(it) },
            )
            SpecialKeysBar(
                mods = mods,
                onToggle = { mods = mods.toggle(it) },
                onKey = { ConnectionHolder.sendKey(it) },
                onModsUsed = { mods = ModifierState() },
                modifier = Modifier.padding(top = 12.dp),
            )
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 12.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            HoldButton("Left", Modifier.weight(1f)) { down ->
                ConnectionHolder.sendButton('l', down)
            }
            HoldButton("Right", Modifier.weight(1f)) { down ->
                ConnectionHolder.sendButton('r', down)
            }
            if (belowPadControls == null) {
                TapButton(
                    label = "\u2328",
                    selected = keyboardOpen,
                    modifier = Modifier.weight(0.6f),
                ) {
                    keyboardOpen = !keyboardOpen
                    if (!keyboardOpen) mods = ModifierState()
                }
            }
        }
    }
}

/**
 * M4: press-and-hold button. Down while the finger is on it, up on release (including a
 * cancelled gesture). It has its own pointer stream, so a finger on the pad or the other
 * button never interferes (Section 6).
 */
@Composable
private fun HoldButton(
    label: String,
    modifier: Modifier = Modifier,
    onPress: (Boolean) -> Unit,
) {
    var pressed by remember { mutableStateOf(false) }
    val press = rememberUpdatedState(onPress)

    Box(
        modifier = modifier
            .clip(RoundedCornerShape(20.dp))
            .background(
                if (pressed) MaterialTheme.colorScheme.primary
                else MaterialTheme.colorScheme.surfaceVariant
            )
            .pointerInput(Unit) {
                awaitEachGesture {
                    awaitFirstDown(requireUnconsumed = false)
                    pressed = true
                    press.value(true)
                    try {
                        waitForUpOrCancellation()
                    } finally {
                        pressed = false
                        press.value(false)
                    }
                }
            }
            .padding(vertical = 18.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label,
            color = if (pressed) MaterialTheme.colorScheme.onPrimary
            else MaterialTheme.colorScheme.onSurfaceVariant,
            style = MaterialTheme.typography.titleMedium,
        )
    }
}

/** M5: the keyboard button. A plain tap toggles; it never touches the mouse buttons. */
@Composable
private fun TapButton(
    label: String,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onTap: () -> Unit,
) {
    val tap = rememberUpdatedState(onTap)
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(20.dp))
            .background(
                if (selected) MaterialTheme.colorScheme.primary
                else MaterialTheme.colorScheme.surfaceVariant
            )
            .pointerInput(Unit) {
                awaitEachGesture {
                    awaitFirstDown(requireUnconsumed = false)
                    if (waitForUpOrCancellation() != null) tap.value()
                }
            }
            .padding(vertical = 18.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label,
            color = if (selected) MaterialTheme.colorScheme.onPrimary
            else MaterialTheme.colorScheme.onSurfaceVariant,
            style = MaterialTheme.typography.titleMedium,
        )
    }
}

/** Closes the soft keyboard of this window (no experimental Compose API needed). */
private fun hideSoftKeyboard(view: View) {
    val manager = view.context.getSystemService(Context.INPUT_METHOD_SERVICE) as? InputMethodManager
    manager?.hideSoftInputFromWindow(view.windowToken, 0)
}
