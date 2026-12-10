package com.padremote.app.input

import org.junit.Assert.assertEquals
import org.junit.Test

/** M9: every hard-coded mode control sends its documented key and modifiers. */
class ModeLogicTest {
    @Test
    fun presentation_buttons_map_to_the_presentation_keys() {
        assertEquals(
            listOf(
                ModeButton("Previous", "left"),
                ModeButton("Next", "right"),
                ModeButton("Start", "f5"),
                ModeButton("Blank", "b"),
                ModeButton("End", "esc"),
            ),
            ModeLogic.buttons(ControlMode.Presentation),
        )
    }

    @Test
    fun media_buttons_map_to_playback_volume_and_seek_keys() {
        assertEquals(
            listOf(
                ModeButton("Seek back", "left"),
                ModeButton("Play/Pause", "space"),
                ModeButton("Seek forward", "right"),
                ModeButton("Volume down", "down"),
                ModeButton("Volume up", "up"),
            ),
            ModeLogic.buttons(ControlMode.Media),
        )
    }

    @Test
    fun browser_pdf_buttons_map_to_navigation_tab_zoom_and_page_keys() {
        assertEquals(
            listOf(
                ModeButton("Back", "left", listOf("alt")),
                ModeButton("Forward", "right", listOf("alt")),
                ModeButton("New tab", "t", listOf("ctrl")),
                ModeButton("Zoom in", "=", listOf("ctrl", "shift")),
                ModeButton("Zoom out", "-", listOf("ctrl")),
                ModeButton("Page up", "pageup"),
                ModeButton("Page down", "pagedown"),
            ),
            ModeLogic.buttons(ControlMode.BrowserPdf),
        )
    }
}
