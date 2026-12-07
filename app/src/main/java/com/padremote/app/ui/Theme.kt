package com.padremote.app.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// PLAN.md Section 7: dark theme, rounded glassy cards.
private val DarkColors = darkColorScheme(
    primary = Color(0xFF8AB4F8),
    onPrimary = Color(0xFF0B1020),
    secondary = Color(0xFF9AD0C2),
    background = Color(0xFF0E0E12),
    onBackground = Color(0xFFE6E6EC),
    surface = Color(0xFF15151B),
    onSurface = Color(0xFFE6E6EC),
    surfaceVariant = Color(0xFF1F1F27),
    onSurfaceVariant = Color(0xFFB6B6C2),
)

// Status pill dots (PLAN.md Section 7: green connected, amber connecting, red disconnected).
val StatusGreen = Color(0xFF4CAF50)
val StatusAmber = Color(0xFFFFB300)
val StatusRed = Color(0xFFEF5350)

@Composable
fun PadRemoteTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = DarkColors, content = content)
}
