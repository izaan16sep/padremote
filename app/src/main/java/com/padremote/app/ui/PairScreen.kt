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
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import com.padremote.app.Tunables
import com.padremote.app.data.PairedPcStore
import com.padremote.app.net.ConnState
import com.padremote.app.net.PairingLogic

/**
 * Pairing (PLAN.md Section 4.3). M2 typed the LAN IP and PIN; M7 adds "Scan QR code"
 * through Google's code scanner (a Play-services module, so no camera permission is
 * needed) and remembers the PC for token reconnects. A revoked token lands here with
 * the PC's reason in [error].
 */
@Composable
fun PairScreen(
    state: ConnState,
    error: String?,
    onConnect: (ip: String, pin: String, port: Int, fingerprint: String) -> Unit,
    onDisconnect: () -> Unit,
    onClose: () -> Unit,
    onOpenPerformance: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var ip by rememberSaveable { mutableStateOf("") }
    var pin by rememberSaveable { mutableStateOf("") }
    var fingerprint by rememberSaveable { mutableStateOf("") }
    var port by rememberSaveable { mutableStateOf(Tunables.TCP_PORT) }
    var scanError by rememberSaveable { mutableStateOf<String?>(null) }
    val context = LocalContext.current
    val connecting = state is ConnState.Connecting || state is ConnState.Reconnecting
    val connected = state as? ConnState.Connected

    // M7: a revoked token still leaves the PC name and IP behind, so fill them in (only
    // when the fields are empty, never over something the user typed).
    val paired by PairedPcStore.paired.collectAsState()
    LaunchedEffect(paired?.lastIp) {
        val saved = paired ?: return@LaunchedEffect
        if (ip.isBlank() && saved.lastIp.isNotBlank()) {
            ip = saved.lastIp
            port = saved.port
        }
    }

    // The scanner is a Play-services UI; getClient rarely fails, but a phone without
    // Play services must not crash. The manual IP + PIN fields always stay usable.
    val scanner = remember(context) {
        runCatching {
            GmsBarcodeScanning.getClient(
                context,
                GmsBarcodeScannerOptions.Builder()
                    .setBarcodeFormats(Barcode.FORMAT_QR_CODE)
                    .build(),
            )
        }.getOrNull()
    }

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
            "On the PC, start the PadRemote server and open the tray menu, then choose " +
                "Pair phone. Scan the QR code, or type the LAN IP, PIN and TLS fingerprint it shows.",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        OutlinedButton(
            onClick = {
                scanError = null
                val client = scanner
                if (client == null) {
                    scanError = "QR scanning is not available on this phone. Type the IP, PIN and TLS fingerprint."
                    return@OutlinedButton
                }
                try {
                    client.startScan()
                        .addOnSuccessListener { barcode ->
                            val offer = PairingLogic.parseOffer(barcode.rawValue)
                            if (offer == null) {
                                scanError = "That QR code is not a PadRemote pairing code."
                            } else {
                                ip = offer.host
                                pin = offer.pin
                                port = offer.port
                                fingerprint = offer.fingerprint
                                onConnect(offer.host, offer.pin, offer.port, offer.fingerprint)
                            }
                        }
                        .addOnCanceledListener { }
                        .addOnFailureListener {
                            scanError = "The scanner could not start. Type the IP, PIN and TLS fingerprint instead."
                        }
                } catch (_: Exception) {
                    scanError = "The scanner could not start. Type the IP, PIN and TLS fingerprint instead."
                }
            },
            enabled = !connecting,
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Scan QR code") }

        Text(
            "or type them",
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (!paired?.token.isNullOrBlank() && paired?.fingerprint.isNullOrBlank()) {
            Text(
                "Security update: scan the PC's new pairing QR code to pair again.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.error,
            )
        }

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
        OutlinedTextField(
            value = fingerprint,
            onValueChange = { fingerprint = it.take(95) },
            label = { Text("TLS SHA-256 fingerprint") },
            placeholder = { Text("64 hexadecimal characters") },
            singleLine = true,
            enabled = !connecting,
            modifier = Modifier.fillMaxWidth(),
        )
        Text(
            "Port $port",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        val message = scanError ?: error
        if (message != null) {
            Text(
                text = message,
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
                    Text(
                        if (state is ConnState.Reconnecting) "Reconnecting…" else "Connecting…",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
                // M7: automatic retries stop only when the user says so, so this is always
                // reachable while the pill says Reconnecting.
                TextButton(onClick = onDisconnect) { Text("Stop") }
            }
            else -> {
                Button(
                    onClick = { onConnect(ip, pin, port, fingerprint) },
                    enabled = ip.isNotBlank() &&
                        pin.length == Tunables.PIN_DIGITS &&
                        PairingLogic.normalizeFingerprint(fingerprint) != null,
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("Connect") }
            }
        }

        Spacer(Modifier.height(4.dp))
        TextButton(onClick = onOpenPerformance) { Text("Performance setup") }
        TextButton(onClick = onClose) { Text("Close") }
    }
}
