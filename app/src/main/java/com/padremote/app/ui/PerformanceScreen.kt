package com.padremote.app.ui

import android.Manifest
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.LifecycleOwner
import com.padremote.app.net.WifiDiagnostics
import com.padremote.app.perf.PerfFix
import com.padremote.app.perf.PerfRow
import com.padremote.app.perf.PerfSnapshot
import com.padremote.app.perf.PerfState
import com.padremote.app.perf.PerformanceCheck

/**
 * Performance setup (C-13, Section 7.6). A beginner checklist with a tick or a cross,
 * one plain sentence and a Fix button per row. It re-reads every value on ON_RESUME, so
 * a tick turns green when the user comes back from a system screen.
 */
@Composable
fun PerformanceScreen(onClose: () -> Unit, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val activity = remember(context) { context.findActivity() }
    val lifecycleOwner = activity as? LifecycleOwner
    var refresh by remember { mutableStateOf(0) }

    val notificationsLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        if (!granted && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            openNotificationSettings(context)
        }
        refresh++
    }

    DisposableEffect(lifecycleOwner) {
        val owner = lifecycleOwner
        if (owner == null) {
            onDispose { }
        } else {
            val observer = LifecycleEventObserver { _, event ->
                if (event == Lifecycle.Event.ON_RESUME) refresh++
            }
            owner.lifecycle.addObserver(observer)
            onDispose { owner.lifecycle.removeObserver(observer) }
        }
    }

    val rows = remember(refresh) { PerformanceCheck.rows(readSnapshot(context)) }

    val onFix: (PerfFix) -> Unit = { fix ->
        when (fix) {
            PerfFix.REQUEST_IGNORE_BATTERY -> requestIgnoreBattery(context)
            PerfFix.REQUEST_NOTIFICATIONS -> {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    notificationsLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                } else {
                    openNotificationSettings(context)
                }
            }
            PerfFix.OPEN_BATTERY_SAVER -> open(
                context,
                Intent(Settings.ACTION_BATTERY_SAVER_SETTINGS),
            )
            PerfFix.OPEN_DATA_SAVER -> open(
                context,
                // Settings.ACTION_DATA_SAVER_SETTINGS is @hide, so use the action string.
                Intent("android.settings.DATA_SAVER_SETTINGS"),
            )
            PerfFix.OPEN_AUTOSTART -> openAutostart(context)
            PerfFix.OPEN_WIFI -> open(context, Intent(Settings.ACTION_WIFI_SETTINGS))
        }
        refresh++
    }

    BackHandler(onBack = onClose)

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text("Performance setup", style = MaterialTheme.typography.headlineSmall)
        Text(
            "Do these once. A green tick is good. A red cross needs a tap on Fix.",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        rows.forEach { row ->
            CheckRow(row = row, onFix = { onFix(row.fix) })
        }
        TextButton(onClick = onClose) { Text("Close") }
    }
}

@Composable
private fun CheckRow(row: PerfRow, onFix: () -> Unit) {
    val color = when (row.state) {
        PerfState.OK -> Green
        PerfState.FAIL -> MaterialTheme.colorScheme.error
        PerfState.UNKNOWN -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    val glyph = when (row.state) {
        PerfState.OK -> "\u2713"
        PerfState.FAIL -> "\u2717"
        PerfState.UNKNOWN -> "\u2022"
    }

    Card(modifier = Modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier.padding(12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(text = glyph, color = color, style = MaterialTheme.typography.titleLarge)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(row.label, style = MaterialTheme.typography.labelLarge)
                Text(row.sentence, style = MaterialTheme.typography.bodyMedium)
            }
            Spacer(Modifier.width(8.dp))
            TextButton(onClick = onFix) {
                Text("Fix", fontSize = 14.sp)
            }
        }
    }
}

/** Reads the system values once; kept out of the pure checklist so that stays testable. */
private fun readSnapshot(context: Context): PerfSnapshot {
    val power = context.getSystemService(Context.POWER_SERVICE) as? PowerManager
    val connectivity =
        context.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
    val wifi = WifiDiagnostics(context)

    val ignoringBattery = try {
        power?.isIgnoringBatteryOptimizations(context.packageName) == true
    } catch (_: Exception) {
        false
    }
    val notificationsAllowed = Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
        context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) ==
        PackageManager.PERMISSION_GRANTED
    val batterySaver = try {
        power?.isPowerSaveMode == true
    } catch (_: Exception) {
        false
    }
    val dataSaver = try {
        connectivity?.restrictBackgroundStatus ==
            ConnectivityManager.RESTRICT_BACKGROUND_STATUS_ENABLED
    } catch (_: Exception) {
        false
    }
    return PerfSnapshot(
        ignoringBatteryOptimizations = ignoringBattery,
        notificationsAllowed = notificationsAllowed,
        batterySaverOn = batterySaver,
        dataSaverRestricted = dataSaver,
        band = wifi.band(),
        linkSpeedMbps = wifi.linkSpeedMbps(),
    )
}

private fun requestIgnoreBattery(context: Context) {
    val direct = Intent(
        Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
        Uri.parse("package:${context.packageName}"),
    )
    if (open(context, direct)) return
    open(context, Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
}

private fun openNotificationSettings(context: Context) {
    open(
        context,
        Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
            .putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName),
    )
}

/** Vendor autostart screens cannot be detected, so try the known ones and fall back. */
private fun openAutostart(context: Context) {
    for (component in AUTOSTART_COMPONENTS) {
        if (open(context, Intent().setComponent(component))) return
    }
    open(
        context,
        Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS)
            .setData(Uri.parse("package:${context.packageName}")),
    )
}

private fun open(context: Context, intent: Intent): Boolean {
    return try {
        context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        true
    } catch (_: Exception) {
        false
    }
}

private val AUTOSTART_COMPONENTS = listOf(
    ComponentName(
        "com.miui.securitycenter",
        "com.miui.permcenter.autostart.AutoStartManagementActivity",
    ),
    ComponentName(
        "com.coloros.safecenter",
        "com.coloros.safecenter.permission.startup.StartupAppListActivity",
    ),
    ComponentName(
        "com.oppo.safe",
        "com.oppo.safe.permission.startup.StartupAppListActivity",
    ),
    ComponentName(
        "com.vivo.permissionmanager",
        "com.vivo.permissionmanager.activity.BgStartUpManagerActivity",
    ),
    ComponentName(
        "com.huawei.systemmanager",
        "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity",
    ),
    ComponentName(
        "com.huawei.systemmanager",
        "com.huawei.systemmanager.optimize.process.ProtectActivity",
    ),
    ComponentName(
        "com.samsung.android.lool",
        "com.samsung.android.sm.ui.battery.BatteryActivity",
    ),
    ComponentName(
        "com.samsung.android.sm_cn",
        "com.samsung.android.sm.ui.battery.BatteryActivity",
    ),
)

private val Green = Color(0xFF2E7D32)
