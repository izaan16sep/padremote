package com.padremote.app.ui

import android.content.pm.ApplicationInfo
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.padremote.app.DebugStats
import com.padremote.app.Tuning
import kotlinx.coroutines.delay
import kotlin.math.roundToInt

/**
 * Debug overlay (C-09), toggled by a long-press on the status pill (Section 7).
 * Shows RTT, send Hz, the last dx/dy and the session. Loss cannot be measured on the
 * phone: it is printed on the PC console by `--debug`.
 */
@Composable
fun DebugOverlay(modifier: Modifier = Modifier) {
    var pulse by remember { mutableStateOf(0) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(250)
            pulse++
        }
    }
    val values = remember(pulse) {
        Snapshot(
            rtt = DebugStats.rttMs,
            hz = DebugStats.sendHz,
            dx = DebugStats.lastDx,
            dy = DebugStats.lastDy,
            session = DebugStats.session,
        )
    }

    val context = LocalContext.current
    val debugBuild = remember {
        (context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0
    }
    var tuning by remember { mutableStateOf(false) }

    Card(modifier = modifier) {
        Column(Modifier.padding(12.dp)) {
            Text(
                "RTT  ${if (values.rtt >= 0) "${values.rtt} ms" else "—"}",
                style = MaterialTheme.typography.labelMedium,
            )
            Text("send ${values.hz}/s", style = MaterialTheme.typography.labelMedium)
            Text(
                "last dx ${values.dx}  dy ${values.dy}",
                style = MaterialTheme.typography.labelMedium,
            )
            Text(
                "session ${"%08x".format(values.session)}",
                style = MaterialTheme.typography.labelMedium,
            )
            if (debugBuild) {
                TextButton(onClick = { tuning = true }) { Text("Tune") }
            }
        }
    }

    if (tuning) TuningDialog(onClose = { tuning = false })
}

private data class Snapshot(val rtt: Int, val hz: Int, val dx: Int, val dy: Int, val session: Int)

@Composable
private fun TuningDialog(onClose: () -> Unit) {
    var speedBase by remember { mutableStateOf(Tuning.speedBase) }
    var accelA by remember { mutableStateOf(Tuning.accelA) }
    var v0 by remember { mutableStateOf(Tuning.v0) }
    var v1 by remember { mutableStateOf(Tuning.v1) }
    var sendHz by remember { mutableStateOf(Tuning.sendHz.toFloat()) }

    AlertDialog(
        onDismissRequest = onClose,
        confirmButton = { TextButton(onClick = onClose) { Text("Done") } },
        title = { Text("Tuning (debug build)") },
        text = {
            Column {
                TuneSlider("SPEED_BASE", speedBase, 0.4f, 3.0f) {
                    speedBase = it
                    Tuning.speedBase = it
                }
                TuneSlider("ACCEL_A", accelA, 0f, 5f) {
                    accelA = it
                    Tuning.accelA = it
                }
                TuneSlider("V0 (dp/ms)", v0, 0.01f, 0.5f) {
                    v0 = it
                    Tuning.v0 = it
                }
                TuneSlider("V1 (dp/ms)", v1, 0.2f, 3.0f) {
                    v1 = it
                    Tuning.v1 = it
                }
                TuneSlider("SEND_HZ", sendHz, 60f, 200f) {
                    sendHz = it
                    Tuning.sendHz = it.roundToInt()
                }
            }
        },
    )
}

@Composable
private fun TuneSlider(label: String, value: Float, from: Float, to: Float, onChange: (Float) -> Unit) {
    Text(
        "$label  ${"%.2f".format(value)}",
        style = MaterialTheme.typography.labelMedium,
        modifier = Modifier.padding(top = 8.dp),
    )
    Slider(value = value, onValueChange = onChange, valueRange = from..to)
}
