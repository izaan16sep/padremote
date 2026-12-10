package com.padremote.app.ui

import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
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
import androidx.compose.material3.Slider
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
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.padremote.app.media.NowLogic
import com.padremote.app.media.NowPlaying
import com.padremote.app.net.ConnectionHolder

/**
 * The Now tab (Section 7.3, M8): album art, title, artist, progress/seek, play/pause,
 * previous/next, a volume slider and mute. While this screen is composed it asks the PC
 * for `now`; the lock-screen notification keeps the same data alive in the background.
 */
@Composable
fun NowScreen(modifier: Modifier = Modifier) {
    val now by ConnectionHolder.now.collectAsState()

    DisposableEffect(Unit) {
        ConnectionHolder.setMediaVisible(true)
        onDispose { ConnectionHolder.setMediaVisible(false) }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(20.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Artwork(now)
        Text(
            text = if (now?.hasTrack == true) now?.title.orEmpty() else "Nothing playing",
            style = MaterialTheme.typography.headlineSmall,
            textAlign = TextAlign.Center,
        )
        Text(
            text = when {
                now?.hasTrack != true -> "Start a track on the PC. It will show here."
                now?.artist.isNullOrBlank() -> "Unknown artist"
                else -> now?.artist.orEmpty()
            },
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
        )

        if (now?.hasTrack == true) ProgressRow(now!!)

        Row(
            horizontalArrangement = Arrangement.spacedBy(18.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            RoundButton("\u23EE") { ConnectionHolder.sendMedia("prev") }
            RoundButton(
                if (now?.playing == true) "\u23F8" else "\u25B6",
                large = true,
            ) { ConnectionHolder.sendMedia("playpause") }
            RoundButton("\u23ED") { ConnectionHolder.sendMedia("next") }
        }

        VolumeRow(now)
    }
}

@Composable
private fun Artwork(now: NowPlaying?) {
    val bitmap = remember(now?.art) {
        now?.art?.let { runCatching { BitmapFactory.decodeByteArray(it, 0, it.size) }.getOrNull() }
    }
    Box(
        modifier = Modifier
            .size(230.dp)
            .clip(RoundedCornerShape(28.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant),
        contentAlignment = Alignment.Center,
    ) {
        if (bitmap != null) {
            Image(
                bitmap = bitmap.asImageBitmap(),
                contentDescription = "Album art",
                modifier = Modifier.fillMaxSize(),
                contentScale = ContentScale.Crop,
            )
        } else {
            Text("\u266A", style = MaterialTheme.typography.displayLarge, color = Color.Gray)
        }
    }
}

@Composable
private fun ProgressRow(now: NowPlaying) {
    var scrub by remember { mutableStateOf<Float?>(null) }
    val duration = now.durMs.coerceAtLeast(0L)
    val shown = scrub ?: now.posMs.toFloat().coerceIn(0f, duration.toFloat().coerceAtLeast(0f))
    Column(Modifier.fillMaxWidth()) {
        if (duration > 0L) {
            Slider(
                value = shown,
                valueRange = 0f..duration.toFloat(),
                onValueChange = { scrub = it },
                onValueChangeFinished = {
                    scrub?.let { ConnectionHolder.seekTo(it.toLong()) }
                    scrub = null
                },
            )
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(NowLogic.formatMs(shown.toLong()), style = MaterialTheme.typography.labelMedium)
                Text(NowLogic.formatMs(duration), style = MaterialTheme.typography.labelMedium)
            }
        } else {
            // A live stream often reports no length: show activity, not a fake bar.
            Text(
                "Live / unknown length",
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun VolumeRow(now: NowPlaying?) {
    var drag by remember { mutableStateOf<Float?>(null) }
    val volume = (drag ?: now?.vol?.toFloat() ?: 0f).coerceIn(0f, 100f)
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Box(
            modifier = Modifier
                .size(48.dp)
                .clip(RoundedCornerShape(16.dp))
                .background(
                    if (now?.mute == true) MaterialTheme.colorScheme.primary
                    else MaterialTheme.colorScheme.surfaceVariant
                )
                .clickable { ConnectionHolder.sendMedia("mute") },
            contentAlignment = Alignment.Center,
        ) {
            Text(
                if (now?.mute == true) "\uD83D\uDD07" else "\uD83D\uDD0A",
                style = MaterialTheme.typography.titleMedium,
                color = if (now?.mute == true) MaterialTheme.colorScheme.onPrimary
                else MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Slider(
            value = volume,
            valueRange = 0f..100f,
            onValueChange = { drag = it },
            onValueChangeFinished = {
                drag?.let { ConnectionHolder.sendVolume(it.toInt()) }
                drag = null
            },
            modifier = Modifier.weight(1f),
        )
        Text("${volume.toInt()}%", style = MaterialTheme.typography.labelMedium)
    }
}

@Composable
private fun RoundButton(label: String, large: Boolean = false, onTap: () -> Unit) {
    val size = if (large) 76.dp else 60.dp
    Box(
        modifier = Modifier
            .size(size)
            .clip(RoundedCornerShape(50))
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .clickable(onClick = onTap),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label,
            style = if (large) MaterialTheme.typography.headlineMedium
            else MaterialTheme.typography.titleLarge,
            color = MaterialTheme.colorScheme.onSurface,
        )
    }
}
