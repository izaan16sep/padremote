package com.padremote.app.ui

import android.os.SystemClock
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.unit.dp
import com.padremote.app.Tunables
import com.padremote.app.pc.HoldMath
import com.padremote.app.pc.PendingPower
import com.padremote.app.pc.PowerAction
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * One power button (Section 7.2). Lock and Sleep act on a tap. Restart and Shutdown (red)
 * need a [Tunables.HOLD_MS] press-and-hold with a progress ring and one haptic tick.
 */
@Composable
fun PowerButton(
    action: PowerAction,
    enabled: Boolean,
    onConfirmed: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val haptic = LocalHapticFeedback.current
    val scope = rememberCoroutineScope()
    val confirmed = rememberUpdatedState(onConfirmed)
    var heldMs by remember { mutableLongStateOf(0L) }
    var holding by remember { mutableStateOf(false) }
    val danger = action.needsHold
    val base = if (danger) MaterialTheme.colorScheme.errorContainer
    else MaterialTheme.colorScheme.surfaceVariant

    Box(
        modifier = modifier
            .alpha(if (enabled) 1f else 0.4f)
            .clip(RoundedCornerShape(20.dp))
            .background(base)
            .pointerInput(enabled, action) {
                if (!enabled) return@pointerInput
                awaitEachGesture {
                    awaitFirstDown(requireUnconsumed = false)
                    if (!danger) {
                        // Lock and Sleep: act when the finger lifts inside the button.
                        if (waitForUpOrCancellation() != null) confirmed.value()
                        return@awaitEachGesture
                    }
                    val startedAt = SystemClock.elapsedRealtime()
                    holding = true
                    var ticker: Job? = scope.launch {
                        while (true) {
                            heldMs = SystemClock.elapsedRealtime() - startedAt
                            if (HoldMath.confirmed(heldMs)) {
                                haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                                confirmed.value()
                                return@launch
                            }
                            delay(Tunables.BANNER_TICK_MS / 5)
                        }
                    }
                    try {
                        waitForUpOrCancellation()
                    } finally {
                        ticker?.cancel()
                        ticker = null
                        holding = false
                        heldMs = 0L
                    }
                }
            }
            .padding(vertical = 18.dp),
        contentAlignment = Alignment.Center,
    ) {
        if (holding) {
            CircularProgressIndicator(
                progress = { HoldMath.progress(heldMs) },
                modifier = Modifier.size(28.dp),
                strokeWidth = 3.dp,
            )
        } else {
            Text(
                action.label,
                style = MaterialTheme.typography.titleMedium,
                color = if (danger) MaterialTheme.colorScheme.onErrorContainer
                else MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

/** The 30 s banner with Cancel (Section 7.2). It removes itself when the countdown ends. */
@Composable
fun PowerBanner(
    pending: PendingPower,
    onCancel: () -> Unit,
    onFinished: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var now by remember { mutableLongStateOf(SystemClock.elapsedRealtime()) }
    LaunchedEffect(pending) {
        while (true) {
            now = SystemClock.elapsedRealtime()
            if (pending.finished(now)) {
                onFinished()
                return@LaunchedEffect
            }
            delay(Tunables.BANNER_TICK_MS)
        }
    }
    val verb = if (pending.action == PowerAction.Restart) "Restarting" else "Shutting down"
    Row(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(MaterialTheme.colorScheme.errorContainer)
            .padding(start = 16.dp, end = 4.dp, top = 4.dp, bottom = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(
            "$verb in ${pending.remainingS(now)} s",
            color = MaterialTheme.colorScheme.onErrorContainer,
            style = MaterialTheme.typography.bodyLarge,
        )
        TextButton(onClick = onCancel) { Text("Cancel") }
    }
}
