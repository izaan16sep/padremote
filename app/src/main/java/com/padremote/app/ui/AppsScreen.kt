package com.padremote.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import com.padremote.app.net.ConnState
import com.padremote.app.net.ConnectionHolder

/** M9 app tiles show only the server-provided IDs and names, never launch targets. */
@Composable
fun AppsScreen() {
    val apps by ConnectionHolder.apps.collectAsState()
    val state by ConnectionHolder.state.collectAsState()
    val connected = state is ConnState.Connected
    val pcName = (state as? ConnState.Connected)?.pcName

    Column(
        modifier = Modifier.fillMaxSize().padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(
            pcName?.let { "Apps on $it" } ?: "Apps",
            style = MaterialTheme.typography.headlineSmall,
        )
        if (apps.isEmpty()) {
            Box(
                modifier = Modifier.fillMaxWidth().weight(1f),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    if (connected) "No apps are configured on this PC."
                    else "Connect to a PC to receive its app list.",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        } else {
            LazyVerticalGrid(
                columns = GridCells.Fixed(2),
                modifier = Modifier.weight(1f),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                items(apps, key = { it.id }) { app ->
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(112.dp)
                            .clip(RoundedCornerShape(20.dp))
                            .background(MaterialTheme.colorScheme.surfaceVariant)
                            .clickable(enabled = connected) { ConnectionHolder.launchApp(app.id) }
                            .padding(12.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(app.name, style = MaterialTheme.typography.titleMedium)
                    }
                }
            }
        }
    }
}
