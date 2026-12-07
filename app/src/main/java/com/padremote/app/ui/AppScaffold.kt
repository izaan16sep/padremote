package com.padremote.app.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier

/** The five tabs of PLAN.md Section 7. Plain state, no navigation library. */
private enum class Tab(val label: String, val glyph: String) {
    Now("Now", "\u25D4"),
    Pad("Pad", "\u25AD"),
    Apps("Apps", "\u25A6"),
    Modes("Modes", "\u25C8"),
    Pc("PC", "\u25A4"),
}

@Composable
fun AppScaffold(modifier: Modifier = Modifier) {
    var current by rememberSaveable { mutableStateOf(Tab.Pad) }

    Scaffold(
        modifier = modifier.fillMaxSize(),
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
            when (current) {
                Tab.Now -> NowScreen()
                Tab.Pad -> PadScreen()
                Tab.Apps -> AppsScreen()
                Tab.Modes -> ModesScreen()
                Tab.Pc -> PcScreen()
            }
        }
    }
}
