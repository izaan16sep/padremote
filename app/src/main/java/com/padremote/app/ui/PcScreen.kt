package com.padremote.app.ui

import android.graphics.BitmapFactory
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import com.padremote.app.data.SettingsStore
import com.padremote.app.data.PairedPcStore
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
    val deskScenes by ConnectionHolder.deskScenes.collectAsState()
    val deskToggles by ConnectionHolder.deskToggles.collectAsState()
    val deskTools by ConnectionHolder.deskTools.collectAsState()
    val deskWallpapers by ConnectionHolder.deskWallpapers.collectAsState()
    val deskMessage by ConnectionHolder.deskMessage.collectAsState()
    val deskClipboardText by ConnectionHolder.deskClipboardText.collectAsState()
    val deskMacros by ConnectionHolder.deskMacros.collectAsState()
    val deskMonitors by ConnectionHolder.deskMonitors.collectAsState()
    val deskAudioApps by ConnectionHolder.deskAudioApps.collectAsState()
    val deskAudioOutputs by ConnectionHolder.deskAudioOutputs.collectAsState()
    val deskThumbnails by ConnectionHolder.deskThumbnails.collectAsState()
    val pairedPc by PairedPcStore.paired.collectAsState()
    val clipboardManager = LocalClipboardManager.current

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

        Text("Desktop", style = MaterialTheme.typography.titleMedium)
        if (deskMessage != null) {
            Text(
                deskMessage!!,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        if (deskScenes.isNotEmpty()) {
            Text("Scenes", style = MaterialTheme.typography.labelLarge)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                deskScenes.forEach { scene ->
                    PressAction(
                        label = scene.name,
                        enabled = connected != null,
                        onClick = { ConnectionHolder.sendDesk("scene", scene.id) },
                        onLongClick = { ConnectionHolder.sendDesk("scene", "restore") },
                    )
                }
            }
            Text(
                "Hold a scene for Restore.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        deskToggles.forEach { toggle ->
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(toggle.name, modifier = Modifier.weight(1f))
                Switch(
                    checked = toggle.value,
                    enabled = connected != null,
                    onCheckedChange = { value ->
                        ConnectionHolder.sendDesk("toggle", toggle.id, value)
                    },
                )
            }
        }
        if (deskWallpapers.isNotEmpty()) {
            Text("Wallpapers", style = MaterialTheme.typography.labelLarge)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(
                    enabled = connected != null,
                    onClick = { ConnectionHolder.sendDesk("wp", "previous") },
                ) {
                    Text("Previous")
                }
                OutlinedButton(
                    enabled = connected != null,
                    onClick = { ConnectionHolder.sendDesk("wp", "next") },
                ) {
                    Text("Next")
                }
                deskWallpapers.forEach { wallpaper ->
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        OutlinedButton(
                            enabled = connected != null,
                            onClick = { ConnectionHolder.sendDesk("wp", wallpaper.id) },
                        ) {
                            Text(wallpaper.name)
                        }
                        if (deskThumbnails[wallpaper.id] == null) {
                            OutlinedButton(
                                enabled = connected != null,
                                onClick = {
                                    ConnectionHolder.sendDesk("thumb", wallpaper.id)
                                },
                            ) {
                                Text("Preview")
                            }
                        } else {
                            val bytes = deskThumbnails[wallpaper.id]
                            val bitmap = remember(bytes) {
                                bytes?.let {
                                    BitmapFactory.decodeByteArray(it, 0, it.size)
                                        ?.asImageBitmap()
                                }
                            }
                            if (bitmap != null) {
                                Image(
                                    bitmap = bitmap,
                                    contentDescription = wallpaper.name,
                                    modifier = Modifier.size(120.dp),
                                    contentScale = ContentScale.Crop,
                                )
                            }
                        }
                    }
                }
            }
        }
        deskTools.forEach { tool ->
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(tool.name, modifier = Modifier.weight(1f))
                PressAction(
                    label = if (tool.state == "running") "Hold to stop" else "Start",
                    enabled = connected != null,
                    onClick = {
                        if (tool.state != "running") {
                            ConnectionHolder.sendDesk("tool", tool.id, true)
                        }
                    },
                    onLongClick = {
                        if (tool.state == "running") {
                        ConnectionHolder.sendDesk(
                            "tool",
                            tool.id,
                            false,
                        )
                        }
                    },
                )
            }
        }
        Text("Extras", style = MaterialTheme.typography.titleMedium)
        if (connected == null && pairedPc?.wakeMacs?.isNotEmpty() == true) {
            pairedPc?.wakeMacs?.forEach { mac ->
                OutlinedButton(onClick = { ConnectionHolder.wakePc(mac) }) {
                    Text("Wake PC")
                }
            }
        } else if (pairedPc?.wakeMacs.isNullOrEmpty()) {
            Text(
                "Wake-on-LAN addresses appear after the PC connects securely once.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        if (deskMonitors.isNotEmpty()) {
            Text("Move cursor to monitor", style = MaterialTheme.typography.labelLarge)
            deskMonitors.forEach { monitor ->
                OutlinedButton(
                    enabled = connected != null,
                    onClick = { ConnectionHolder.sendDesk("monitor", monitor.id) },
                ) {
                    Text("${monitor.name} · ${monitor.width}×${monitor.height}")
                }
            }
        }
        if (deskMacros.isNotEmpty()) {
            Text("Macros", style = MaterialTheme.typography.labelLarge)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                deskMacros.forEach { macro ->
                    OutlinedButton(
                        enabled = connected != null,
                        onClick = { ConnectionHolder.sendDesk("macro", macro.id) },
                    ) {
                        Text(macro.name)
                    }
                }
            }
        }
        if (deskAudioOutputs.isNotEmpty()) {
            Text("Output device", style = MaterialTheme.typography.labelLarge)
            deskAudioOutputs.forEach { output ->
                OutlinedButton(
                    enabled = connected != null && !output.isDefault,
                    onClick = { ConnectionHolder.sendDesk("audio_output", output.id) },
                ) {
                    Text(output.name + if (output.isDefault) " · current" else "")
                }
            }
        }
        deskAudioApps.forEach { audioApp ->
            AudioVolumeControl(
                id = audioApp.id,
                name = audioApp.name,
                initialVolume = audioApp.volume,
                enabled = connected != null,
            )
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(
                enabled = connected != null,
                onClick = { ConnectionHolder.sendDesk("layout", "save") },
            ) {
                Text("Save layout")
            }
            PressAction(
                label = "Hold to restore layout",
                enabled = connected != null,
                onClick = {},
                onLongClick = { ConnectionHolder.sendDesk("layout", "restore") },
            )
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf(
                "left_half" to "Left half",
                "right_half" to "Right half",
                "top_left" to "Top left",
                "top_right" to "Top right",
                "bottom_left" to "Bottom left",
                "bottom_right" to "Bottom right",
            ).forEach { (id, label) ->
                OutlinedButton(
                    enabled = connected != null,
                    onClick = { ConnectionHolder.sendDesk("layout", id) },
                ) {
                    Text(label)
                }
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf(
                "internal" to "Internal",
                "clone" to "Clone",
                "extend" to "Extend",
                "external" to "External",
            ).forEach { (id, label) ->
                OutlinedButton(
                    enabled = connected != null,
                    onClick = { ConnectionHolder.sendDesk("display", id) },
                ) {
                    Text(label)
                }
            }
        }
        OutlinedButton(
            enabled = connected != null,
            onClick = { ConnectionHolder.sendDesk("clipboard", "read") },
        ) {
            Text("Request PC clipboard text")
        }
        if (deskClipboardText != null) {
            OutlinedButton(onClick = {
                clipboardManager.setText(AnnotatedString(deskClipboardText.orEmpty()))
            }) {
                Text("Copy received PC text to phone clipboard")
            }
        }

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
@OptIn(ExperimentalFoundationApi::class)
private fun PressAction(
    label: String,
    enabled: Boolean,
    onClick: () -> Unit,
    onLongClick: () -> Unit,
) {
    Surface(
        modifier = Modifier
            .clip(RoundedCornerShape(20.dp))
            .combinedClickable(
                enabled = enabled,
                onClick = onClick,
                onLongClick = onLongClick,
            ),
        color = if (enabled) MaterialTheme.colorScheme.surfaceVariant
        else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f),
        shape = RoundedCornerShape(20.dp),
    ) {
        Text(
            label,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun AudioVolumeControl(
    id: String,
    name: String,
    initialVolume: Int,
    enabled: Boolean,
) {
    var volume by remember(id) { mutableStateOf(initialVolume.toFloat()) }
    Column {
        Text("$name · ${volume.toInt()}%", style = MaterialTheme.typography.labelLarge)
        Slider(
            value = volume,
            enabled = enabled,
            onValueChange = { volume = it },
            onValueChangeFinished = {
                ConnectionHolder.sendDeskNumber("audio_app", id, volume.toInt())
            },
            valueRange = 0f..100f,
        )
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
