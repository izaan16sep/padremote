package com.padremote.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.dp
import com.padremote.app.net.ConnState

/**
 * Status pill from PLAN.md Section 7: PC name with a green / amber / red dot.
 * Tap opens the pairing screen; long-press toggles the debug overlay (C-09).
 */
@Composable
fun StatusPill(
    state: ConnState,
    onClick: () -> Unit,
    onLongClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val color = when (state) {
        is ConnState.Connected -> StatusGreen
        is ConnState.Connecting -> StatusAmber
        is ConnState.Reconnecting -> StatusAmber
        is ConnState.Disconnected -> StatusRed
    }
    val label = when (state) {
        is ConnState.Connected -> state.pcName
        is ConnState.Connecting -> "Connecting…"
        is ConnState.Reconnecting -> "Reconnecting…"
        is ConnState.Disconnected -> "Not connected"
    }
    val rttMs = (state as? ConnState.Connected)?.rttMs

    Row(
        modifier = modifier
            .clip(RoundedCornerShape(50))
            .pointerInput(Unit) {
                detectTapGestures(onTap = { onClick() }, onLongPress = { onLongClick() })
            }
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .padding(horizontal = 14.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(10.dp).clip(CircleShape).background(color))
        Spacer(Modifier.width(8.dp))
        Text(label, style = MaterialTheme.typography.labelLarge)
        Spacer(Modifier.width(8.dp))
        Text(
            text = if (rttMs != null) "$rttMs ms" else "— ms",
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}
