package com.padremote.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.padremote.app.data.SettingsStore
import com.padremote.app.net.ConnState
import com.padremote.app.net.ConnectionHolder
import com.padremote.app.pc.PowerAction
import com.padremote.app.pc.SpeedOptions
import com.padremote.app.pc.StatLevel

/**
 * The PC tab (Section 7.2, M6): CPU/GPU/RAM tiles, power buttons, and the two speed
 * settings. While this screen is composed it subscribes to `stats`; leaving it
 * unsubscribes, so the pad never shares the link with stats it is not showing.
 */
@Composable
fun PcScreen(modifier: Modifier = Modifier) {
    val state by ConnectionHolder.state.collectAsState()
    val stats by ConnectionHolder.stats.collectAsState()
    val trackpad by SettingsStore.trackpad.collectAsState()
    val scroll by SettingsStore.scroll.collectAsState()
    val lockScreenMedia by SettingsStore.lockScreenMedia.collectAsState()
    val connected = state as? ConnState.Connected

    DisposableEffect(Unit) {
        ConnectionHolder.setStatsVisible(true)
        onDispose { ConnectionHolder.setStatsVisible(false) }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text(connected?.pcName ?: "No PC connected", style = MaterialTheme.typography.headlineSmall)

        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            StatTile("CPU", stats?.cpu, Modifier.weight(1f))
            StatTile("GPU", stats?.gpu, Modifier.weight(1f))
            StatTile("RAM", stats?.ram, Modifier.weight(1f))
        }

        Text("Power", style = MaterialTheme.typography.titleMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            PowerButton(PowerAction.Lock, connected != null, { ConnectionHolder.sendPower(PowerAction.Lock) }, Modifier.weight(1f))
            PowerButton(PowerAction.Sleep, connected != null, { ConnectionHolder.sendPower(PowerAction.Sleep) }, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            PowerButton(PowerAction.Restart, connected != null, { ConnectionHolder.sendPower(PowerAction.Restart) }, Modifier.weight(1f))
            PowerButton(PowerAction.Shutdown, connected != null, { ConnectionHolder.sendPower(PowerAction.Shutdown) }, Modifier.weight(1f))
        }
        Text(
            "Restart and Shutdown wait 30 seconds on the PC, so you can save your work. Hold to use them.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        Text("Trackpad speed", style = MaterialTheme.typography.titleMedium)
        Segmented(SpeedOptions.trackpadLabels, trackpad) { SettingsStore.setTrackpad(it) }

        Text("Scroll speed", style = MaterialTheme.typography.titleMedium)
        Segmented(SpeedOptions.scrollLabels, scroll) { SettingsStore.setScroll(it) }
        Text(
            "How far the pointer moves for a finger's move, and how many lines two-finger scroll.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text("PC music on the lock screen", style = MaterialTheme.typography.titleMedium)
                Text(
                    "Show controls for the PC player on this phone's lock screen.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Switch(
                checked = lockScreenMedia,
                onCheckedChange = SettingsStore::setLockScreenMedia,
            )
        }
    }
}

@Composable
private fun StatTile(label: String, percent: Int?, modifier: Modifier = Modifier) {
    val accent = when (StatLevel.of(percent)) {
        StatLevel.Critical -> StatusRed
        StatLevel.Warn -> StatusAmber
        StatLevel.Normal -> MaterialTheme.colorScheme.onSurface
    }
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(20.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .padding(vertical = 18.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(label, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(
            if (percent != null) "$percent%" else "--",
            style = MaterialTheme.typography.headlineSmall,
            color = accent,
        )
    }
}

/** A simple segmented control: one tap selects, and the choice applies at once. */
@Composable
private fun Segmented(
    labels: List<String>,
    selected: Int,
    onSelect: (Int) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant),
    ) {
        labels.forEachIndexed { index, label ->
            val on = index == selected
            Box(
                modifier = Modifier
                    .weight(1f)
                    .clip(RoundedCornerShape(16.dp))
                    .background(if (on) MaterialTheme.colorScheme.primary else Color.Transparent)
                    .clickable { onSelect(index) }
                    .padding(vertical = 14.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    label,
                    style = MaterialTheme.typography.labelLarge,
                    color = if (on) MaterialTheme.colorScheme.onPrimary
                    else MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}
