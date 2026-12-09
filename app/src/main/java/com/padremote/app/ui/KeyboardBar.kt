package com.padremote.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.unit.dp
import com.padremote.app.Tunables
import com.padremote.app.input.KeyAction
import com.padremote.app.input.KeyboardRouter
import com.padremote.app.input.ModifierState
import com.padremote.app.input.TextDiff
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * The invisible field that receives the soft keyboard's text (M5). It always holds one
 * sentinel character; every change is turned into Backspace taps and `text` messages by
 * the pure [KeyboardRouter]. Typed text is never logged.
 */
@Composable
fun KeyboardCatcher(
    focus: FocusRequester,
    mods: ModifierState,
    onModsUsed: () -> Unit,
    onKey: (KeyAction) -> Unit,
    modifier: Modifier = Modifier,
) {
    var value by remember {
        mutableStateOf(
            TextFieldValue(
                Tunables.KEYBOARD_SENTINEL,
                TextRange(Tunables.KEYBOARD_SENTINEL.length),
            ),
        )
    }
    val currentMods = rememberUpdatedState(mods)
    val send = rememberUpdatedState(onKey)
    val used = rememberUpdatedState(onModsUsed)

    fun tap(key: String) {
        val latched = currentMods.value
        send.value(KeyAction.Tap(key, latched.names()))
        if (latched.any) used.value()
    }

    BasicTextField(
        value = value,
        onValueChange = { next ->
            val edit = TextDiff.diff(Tunables.KEYBOARD_SENTINEL, next.text)
            val routed = KeyboardRouter.route(edit, currentMods.value)
            routed.actions.forEach { send.value(it) }
            if (routed.modifiersUsed) used.value()
            // Back to the sentinel, so the next key (even Backspace) is a visible change.
            value = TextFieldValue(
                Tunables.KEYBOARD_SENTINEL,
                TextRange(Tunables.KEYBOARD_SENTINEL.length),
            )
        },
        singleLine = true,
        textStyle = TextStyle(color = Color.Transparent),
        cursorBrush = SolidColor(Color.Transparent),
        keyboardOptions = KeyboardOptions(
            // Password mode keeps the keyboard from composing or auto-correcting words,
            // so every character arrives as it is typed (the field itself is invisible).
            keyboardType = KeyboardType.Password,
            imeAction = ImeAction.Send,
        ),
        keyboardActions = KeyboardActions(onSend = { tap("enter") }),
        modifier = modifier
            .size(1.dp)
            .focusRequester(focus)
            .onPreviewKeyEvent { event ->
                // Hardware / key-event Backspace and Enter (some keyboards use these).
                if (event.type != KeyEventType.KeyDown) return@onPreviewKeyEvent false
                when (event.key) {
                    Key.Backspace -> { tap("backspace"); true }
                    Key.Enter, Key.NumPadEnter -> { tap("enter"); true }
                    else -> false
                }
            },
    )
}

/** The special-keys bar (Section 7.1): one scrolling row above the Left / Right buttons. */
@Composable
fun SpecialKeysBar(
    mods: ModifierState,
    onToggle: (String) -> Unit,
    onKey: (KeyAction) -> Unit,
    onModsUsed: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val latched = rememberUpdatedState(mods)
    val send = rememberUpdatedState(onKey)
    val used = rememberUpdatedState(onModsUsed)

    fun tap(key: String, extra: List<String> = emptyList()) {
        val names = (extra + latched.value.names()).distinct()
        send.value(KeyAction.Tap(key, names))
        if (latched.value.any) used.value()
    }

    Row(
        modifier = modifier
            .fillMaxWidth()
            .horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        BarKey("Esc") { tap("esc") }
        BarKey("Tab") { tap("tab") }
        for (name in listOf("ctrl", "alt", "shift", "win")) {
            BarKey(
                label = name.replaceFirstChar { it.uppercase() },
                selected = mods.isOn(name),
            ) { onToggle(name) }
        }
        BarKey("\u2190", repeat = true) { tap("left") }
        BarKey("\u2191", repeat = true) { tap("up") }
        BarKey("\u2193", repeat = true) { tap("down") }
        BarKey("\u2192", repeat = true) { tap("right") }
        BarKey("Del", repeat = true) { tap("delete") }
        BarKey("Ctrl+C") { tap("c", listOf("ctrl")) }
        BarKey("Ctrl+V") { tap("v", listOf("ctrl")) }
    }
}

/**
 * One key of the bar. A press fires at once; with [repeat] a held press repeats after
 * [Tunables.KEY_REPEAT_DELAY_MS]. It only ever sends taps, and the repeat stops when the
 * finger lifts or the gesture is cancelled, so nothing can stay "held".
 */
@Composable
private fun BarKey(
    label: String,
    selected: Boolean = false,
    repeat: Boolean = false,
    onFire: () -> Unit,
) {
    var pressed by remember { mutableStateOf(false) }
    val fire = rememberUpdatedState(onFire)
    val scope = rememberCoroutineScope()

    Box(
        modifier = Modifier
            .clip(RoundedCornerShape(14.dp))
            .background(
                if (selected || pressed) MaterialTheme.colorScheme.primary
                else MaterialTheme.colorScheme.surfaceVariant,
            )
            .pointerInput(repeat) {
                awaitEachGesture {
                    awaitFirstDown(requireUnconsumed = false)
                    pressed = true
                    fire.value()
                    var job: Job? = null
                    if (repeat) {
                        job = scope.launch {
                            delay(Tunables.KEY_REPEAT_DELAY_MS)
                            while (true) {
                                fire.value()
                                delay(Tunables.KEY_REPEAT_MS)
                            }
                        }
                    }
                    try {
                        waitForUpOrCancellation()
                    } finally {
                        job?.cancel()
                        pressed = false
                    }
                }
            }
            .padding(horizontal = 14.dp, vertical = 12.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label,
            style = MaterialTheme.typography.labelLarge,
            color = if (selected || pressed) MaterialTheme.colorScheme.onPrimary
            else MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}
