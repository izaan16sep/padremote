package com.padremote.app.ui

import android.graphics.BitmapFactory
import android.util.Base64
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import com.padremote.app.net.ConnState
import com.padremote.app.net.ConnectionHolder
import com.padremote.app.net.NowLogic

/** PC player controls and progress (PLAN.md Section 7.3). */
@Composable
fun NowScreen() {
    val now by ConnectionHolder.nowPlaying.collectAsState()
    val state by ConnectionHolder.state.collectAsState()
    val connected = state is ConnState.Connected
    var seekPosition by remember { mutableFloatStateOf(now.positionMs.toFloat()) }
    var seeking by remember { mutableStateOf(false) }
    var volume by remember { mutableFloatStateOf((now.volume ?: 0).toFloat()) }
    var adjustingVolume by remember { mutableStateOf(false) }
    val albumArt = remember(now.artBase64) {
        try {
            now.artBase64?.let {
                val encoded = Base64.decode(it, Base64.DEFAULT)
                BitmapFactory.decodeByteArray(encoded, 0, encoded.size)
            }
        } catch (_: IllegalArgumentException) {
            null
        }
    }
    LaunchedEffect(now.positionMs, now.durationMs) {
        if (!seeking) seekPosition = now.positionMs.toFloat()
    }
    LaunchedEffect(now.volume) {
        if (!adjustingVolume) volume = (now.volume ?: 0).toFloat()
    }

    DisposableEffect(Unit) {
        ConnectionHolder.setNowVisible(true)
        onDispose { ConnectionHolder.setNowVisible(false) }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(20.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(230.dp)
                .clip(RoundedCornerShape(24.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant),
            contentAlignment = Alignment.Center,
        ) {
            if (albumArt != null) {
                Image(
                    bitmap = albumArt.asImageBitmap(),
                    contentDescription = "Album art",
                    modifier = Modifier.fillMaxSize(),
                    contentScale = ContentScale.Crop,
                )
            } else {
                Text("♪", style = MaterialTheme.typography.displayLarge)
            }
        }

        Text(now.title, style = MaterialTheme.typography.headlineSmall)
        Text(
            now.artist.ifBlank {
                if (connected) " " else "Connect to a PC to control its player."
            },
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        Slider(
            value = seekPosition.coerceIn(0f, now.durationMs.toFloat().coerceAtLeast(1f)),
            onValueChange = {
                seeking = true
                seekPosition = it
            },
            onValueChangeFinished = {
                ConnectionHolder.sendMediaAction("seek", seekPosition.toLong())
                seeking = false
            },
            valueRange = 0f..now.durationMs.toFloat().coerceAtLeast(1f),
            enabled = connected && now.durationMs > 0L,
        )
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(NowLogic.formatTime(now.positionMs), style = MaterialTheme.typography.labelSmall)
            Text(NowLogic.formatTime(now.durationMs), style = MaterialTheme.typography.labelSmall)
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceEvenly,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(
                enabled = connected,
                onClick = { ConnectionHolder.sendMediaAction("prev") },
            ) { Text("Previous") }
            TextButton(
                enabled = connected,
                onClick = { ConnectionHolder.sendMediaAction("playpause") },
            ) { Text(if (now.status == "playing") "Pause" else "Play") }
            TextButton(
                enabled = connected,
                onClick = { ConnectionHolder.sendMediaAction("next") },
            ) { Text("Next") }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("Volume", style = MaterialTheme.typography.labelLarge)
            Slider(
                modifier = Modifier.weight(1f),
                value = volume.coerceIn(0f, 100f),
                onValueChange = {
                    adjustingVolume = true
                    volume = it
                },
                onValueChangeFinished = {
                    ConnectionHolder.sendMediaVolume(volume.toInt())
                    adjustingVolume = false
                },
                valueRange = 0f..100f,
                enabled = connected && now.volume != null,
            )
            TextButton(
                enabled = connected,
                onClick = { ConnectionHolder.sendMediaAction("mute") },
            ) { Text("Mute") }
        }
    }
}
