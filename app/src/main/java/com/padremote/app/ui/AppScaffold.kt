package com.padremote.app.ui

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.padremote.app.net.ConnState
import com.padremote.app.net.ConnectionHolder

/** The five tabs of PLAN.md Section 7. Plain state, no navigation library. */
private enum class Tab(val label: String, val glyph: String) {
    Now("Now", "\u25D4"),
    Pad("Pad", "\u25AD"),
    Apps("Apps", "\u25A6"),
    Modes("Modes", "\u25C8"),
    Pc("PC", "\u25A4"),
}

@Composable
fun AppScaffold(
    modifier: Modifier = Modifier,
    viewModel: ConnectionViewModel = viewModel(),
) {
    var current by rememberSaveable { mutableStateOf(Tab.Pad) }
    var pairing by rememberSaveable { mutableStateOf(false) }
    var performance by rememberSaveable { mutableStateOf(false) }
    var debugVisible by rememberSaveable { mutableStateOf(false) }
    val state by viewModel.state.collectAsState()
    val error by viewModel.error.collectAsState()
    val pairingRequired by viewModel.pairingRequired.collectAsState()
    val pendingPower by ConnectionHolder.pendingPower.collectAsState()

    val context = LocalContext.current
    val notificationLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { }

    // First successful connect (C-13): ask for notifications once on Android 13+, then
    // open Performance setup automatically once. SharedPreferences remembers both.
    val connected = state is ConnState.Connected
    // M7: a wrong or revoked token opens the pairing screen with the PC's reason.
    LaunchedEffect(pairingRequired) {
        if (pairingRequired) pairing = true
    }
    LaunchedEffect(connected) {
        if (!connected) return@LaunchedEffect
        pairing = false
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            !prefs.getBoolean(KEY_NOTIFICATIONS_ASKED, false)
        ) {
            prefs.edit().putBoolean(KEY_NOTIFICATIONS_ASKED, true).apply()
            val granted = context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) ==
                PackageManager.PERMISSION_GRANTED
            if (!granted) notificationLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
        if (!prefs.getBoolean(KEY_PERFORMANCE_SHOWN, false)) {
            prefs.edit().putBoolean(KEY_PERFORMANCE_SHOWN, true).apply()
            performance = true
        }
    }

    Scaffold(
        modifier = modifier.fillMaxSize(),
        topBar = {
            Column {
                Box(
                    modifier = Modifier.fillMaxWidth().padding(top = 12.dp, bottom = 4.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    StatusPill(
                        state = state,
                        onClick = { pairing = true },
                        onLongClick = { debugVisible = !debugVisible },
                    )
                }
                // M6: the 30 s Restart / Shutdown banner is visible on every tab.
                pendingPower?.let { pending ->
                    PowerBanner(
                        pending = pending,
                        onCancel = { ConnectionHolder.cancelPower() },
                        onFinished = { ConnectionHolder.clearPending() },
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp),
                    )
                }
            }
        },
        bottomBar = {
            NavigationBar {
                Tab.entries.forEach { tab ->
                    NavigationBarItem(
                        selected = current == tab,
                        onClick = { current = tab },
                        icon = { Text(tab.glyph) },
                        label = { Text(tab.label) },
                    )
                }
            }
        },
    ) { innerPadding ->
        Box(Modifier.fillMaxSize().padding(innerPadding)) {
            if (performance) {
                PerformanceScreen(onClose = { performance = false })
            } else if (pairing) {
                PairScreen(
                    state = state,
                    error = error,
                    onConnect = viewModel::connect,
                    onDisconnect = viewModel::disconnect,
                    onClose = { pairing = false },
                    onOpenPerformance = { performance = true },
                )
            } else {
                when (current) {
                    Tab.Now -> NowScreen()
                    Tab.Pad -> PadScreen()
                    Tab.Apps -> AppsScreen()
                    Tab.Modes -> ModesScreen()
                    Tab.Pc -> PcScreen()
                }
                if (debugVisible) {
                    DebugOverlay(
                        modifier = Modifier
                            .align(Alignment.TopCenter)
                            .padding(top = 8.dp),
                    )
                }
            }
        }
    }
}

private const val PREFS_NAME = "padremote"
private const val KEY_NOTIFICATIONS_ASKED = "notifications_asked"
private const val KEY_PERFORMANCE_SHOWN = "performance_shown"
