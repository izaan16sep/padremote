package com.padremote.app.ui

import androidx.compose.foundation.layout.Box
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
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.padremote.app.net.ConnState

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
    var debugVisible by rememberSaveable { mutableStateOf(false) }
    val state by viewModel.state.collectAsState()
    val error by viewModel.error.collectAsState()

    // Successful connect: drop the pairing sheet and show the tabs.
    LaunchedEffect(state) {
        if (state is ConnState.Connected) pairing = false
    }

    Scaffold(
        modifier = modifier.fillMaxSize(),
        topBar = {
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
            if (pairing) {
                PairScreen(
                    state = state,
                    error = error,
                    onConnect = viewModel::connect,
                    onDisconnect = viewModel::disconnect,
                    onClose = { pairing = false },
                )
            } else {
                when (current) {
                    Tab.Now -> NowScreen()
                    Tab.Pad -> PadScreen(viewModel)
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
