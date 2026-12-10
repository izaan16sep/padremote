package com.padremote.app.input

/** Pure, fixed layouts for the M9 mode controls. */
enum class ControlMode(val label: String) {
    Presentation("Presentation"),
    Media("Media"),
    BrowserPdf("Browser/PDF"),
}

data class ModeButton(
    val label: String,
    val key: String,
    val modifiers: List<String> = emptyList(),
)

object ModeLogic {
    fun buttons(mode: ControlMode): List<ModeButton> = when (mode) {
        ControlMode.Presentation -> listOf(
            ModeButton("Previous", "left"),
            ModeButton("Next", "right"),
            ModeButton("Start", "f5"),
            ModeButton("Blank", "b"),
            ModeButton("End", "esc"),
        )
        ControlMode.Media -> listOf(
            ModeButton("Seek back", "left"),
            ModeButton("Play/Pause", "space"),
            ModeButton("Seek forward", "right"),
            ModeButton("Volume down", "down"),
            ModeButton("Volume up", "up"),
        )
        ControlMode.BrowserPdf -> listOf(
            ModeButton("Back", "left", listOf("alt")),
            ModeButton("Forward", "right", listOf("alt")),
            ModeButton("New tab", "t", listOf("ctrl")),
            ModeButton("Zoom in", "=", listOf("ctrl", "shift")),
            ModeButton("Zoom out", "-", listOf("ctrl")),
            ModeButton("Page up", "pageup"),
            ModeButton("Page down", "pagedown"),
        )
    }
}
