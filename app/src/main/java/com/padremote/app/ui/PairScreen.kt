package com.padremote.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.padremote.app.Tunables
import com.padremote.app.net.ConnState

/**
 * M2 manual pairing (PLAN.md Section 4.3): type the LAN IP the server prints and the
 * 6-digit PIN. No QR and no discovery until M7.
 */
@Composable
fun PairScreen(
    state: ConnState,
    error: String?,
    onConnect: (ip: String, pin: String) -> Unit,
    onDisconnect: () -> Unit,
    onClose: () -> Unit,
    onOpenPerformance: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var ip by rememberSaveable { mutableStateOf("") }
    var pin by rememberSaveable { mutableStateOf("") }
    val connecting = state is ConnState.Connecting
    val connected = state as? ConnState.Connected

    BackHandler(onBack = onClose)

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Connect to PC", style = MaterialTheme.typography.headlineSmall)
        Text(
            "Run the PadRemote server on the PC. It prints a LAN IP and a 6-digit PIN. " +
                "Type them here.",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        OutlinedTextField(
            value = ip,
            onValueChange = { ip = it.trim() },
            label = { Text("PC IP address") },
            placeholder = { Text("192.168.43.5") },
            singleLine = true,
            enabled = !connecting,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = pin,
            onValueChange = { value ->
                pin = value.filter { it.isDigit() }.take(Tunables.PIN_DIGITS)
            },
            label = { Text("PIN") },
            placeholder = { Text("123456") },
            singleLine = true,
            enabled = !connecting,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            modifier = Modifier.fillMaxWidth(),
        )

        if (error != null) {
            Text(
                text = error,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.error,
            )
        }

        when {
            connected != null -> {
                Text(
                    "Connected to ${connected.pcName}" +
                        (connected.rttMs?.let { " · $it ms" } ?: ""),
                    style = MaterialTheme.typography.bodyLarge,
                )
                TextButton(onClick = onDisconnect) { Text("Disconnect") }
            }
            connecting -> {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                    Text("Connecting…", style = MaterialTheme.typography.bodyMedium)
                }
            }
            else -> {
                Button(
                    onClick = { onConnect(ip, pin) },
                    enabled = ip.isNotBlank() && pin.length == Tunables.PIN_DIGITS,
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("Connect") }
            }
        }

        Spacer(Modifier.height(4.dp))
        TextButton(onClick = onOpenPerformance) { Text("Performance setup") }
        TextButton(onClick = onClose) { Text("Close") }
    }
}
