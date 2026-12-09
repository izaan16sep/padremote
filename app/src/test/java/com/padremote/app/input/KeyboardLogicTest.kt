package com.padremote.app.input

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** M5: the pure keyboard logic (no android.*, C-05). */
class KeyboardLogicTest {
    private val s = "\u200B"   // the sentinel the hidden field always holds

    // --- TextDiff ---
    @Test
    fun typing_one_letter_is_one_typed_char() {
        assertEquals(TextEdit(0, "a"), TextDiff.diff(s, s + "a"))
    }

    @Test
    fun deleting_the_sentinel_is_one_backspace() {
        assertEquals(TextEdit(1, ""), TextDiff.diff(s, ""))
    }

    @Test
    fun a_replacement_is_backspaces_then_text() {
        assertEquals(TextEdit(1, "ab"), TextDiff.diff(s, "ab"))
    }

    @Test
    fun no_change_is_an_empty_edit() {
        assertEquals(TextEdit(0, ""), TextDiff.diff(s, s))
    }

    // --- JSON lines ---
    @Test
    fun text_line_escapes_quotes_backslashes_and_controls() {
        assertEquals(
            """{"t":"text","s":"a\"b\\c\nd"}""",
            KeyAction.Text("a\"b\\c\nd").toLine(),
        )
    }

    @Test
    fun urdu_and_emoji_pass_through_unchanged() {
        assertEquals("""{"t":"text","s":"اردو"}""", KeyAction.Text("اردو").toLine())
        assertEquals("""{"t":"text","s":"😀"}""", KeyAction.Text("😀").toLine())
    }

    @Test
    fun key_tap_line_lists_its_modifiers() {
        assertEquals(
            """{"t":"key","k":"c","s":"tap","mods":["ctrl"]}""",
            KeyAction.Tap("c", listOf("ctrl")).toLine(),
        )
        assertEquals(
            """{"t":"key","k":"enter","s":"tap","mods":[]}""",
            KeyAction.Tap("enter").toLine(),
        )
    }

    @Test
    fun a_control_character_becomes_a_u_escape() {
        assertEquals("""{"t":"text","s":"\u0001"}""", KeyAction.Text("\u0001").toLine())
    }

    // --- ModifierState ---
    @Test
    fun toggling_twice_clears_a_modifier() {
        val on = ModifierState().toggle("ctrl")
        assertTrue(on.ctrl)
        assertTrue(on.any)
        assertFalse(on.toggle("ctrl").any)
    }

    @Test
    fun names_come_out_in_a_fixed_order() {
        val state = ModifierState().toggle("win").toggle("shift").toggle("ctrl")
        assertEquals(listOf("ctrl", "shift", "win"), state.names())
    }

    @Test
    fun an_unknown_modifier_is_ignored() {
        assertEquals(ModifierState(), ModifierState().toggle("hyper"))
    }

    // --- KeyboardRouter ---
    @Test
    fun plain_text_goes_out_as_text() {
        val routed = KeyboardRouter.route(TextEdit(0, "hello"), ModifierState())
        assertEquals(listOf<KeyAction>(KeyAction.Text("hello")), routed.actions)
        assertFalse(routed.modifiersUsed)
    }

    @Test
    fun backspaces_come_before_text() {
        val routed = KeyboardRouter.route(TextEdit(2, "x"), ModifierState())
        assertEquals(
            listOf(KeyAction.Tap("backspace"), KeyAction.Tap("backspace"), KeyAction.Text("x")),
            routed.actions,
        )
    }

    @Test
    fun a_latched_ctrl_turns_one_letter_into_a_shortcut_and_is_used_up() {
        val routed = KeyboardRouter.route(TextEdit(0, "C"), ModifierState(ctrl = true))
        assertEquals(listOf<KeyAction>(KeyAction.Tap("c", listOf("ctrl"))), routed.actions)
        assertTrue(routed.modifiersUsed)
    }

    @Test
    fun a_latched_modifier_does_not_swallow_non_ascii_text_but_is_dropped() {
        val routed = KeyboardRouter.route(TextEdit(0, "ا"), ModifierState(ctrl = true))
        assertEquals(listOf<KeyAction>(KeyAction.Text("ا")), routed.actions)
        assertTrue(routed.modifiersUsed)
    }

    @Test
    fun a_latched_modifier_applies_to_the_first_backspace_only() {
        val routed = KeyboardRouter.route(TextEdit(2, ""), ModifierState(ctrl = true))
        assertEquals(
            listOf(KeyAction.Tap("backspace", listOf("ctrl")), KeyAction.Tap("backspace")),
            routed.actions,
        )
        assertTrue(routed.modifiersUsed)
    }

    @Test
    fun a_space_with_a_modifier_is_the_space_key() {
        assertEquals("space", KeyboardRouter.shortcutKey(" "))
        assertNull(KeyboardRouter.shortcutKey("ab"))
        assertNull(KeyboardRouter.shortcutKey("!"))
    }

    // --- chunk ---
    @Test
    fun short_text_is_one_chunk() {
        assertEquals(listOf("abc"), KeyboardRouter.chunk("abc", 10))
    }

    @Test
    fun long_text_is_split_and_loses_nothing() {
        val text = "a".repeat(25)
        val pieces = KeyboardRouter.chunk(text, 10)
        assertEquals(listOf(10, 10, 5), pieces.map { it.length })
        assertEquals(text, pieces.joinToString(""))
    }

    @Test
    fun an_emoji_is_never_cut_in_half() {
        val text = "aaaaaaaaa" + "😀" + "bb"          // the emoji starts at index 9
        val pieces = KeyboardRouter.chunk(text, 10)
        assertEquals(text, pieces.joinToString(""))
        for (piece in pieces) {
            assertFalse(Character.isHighSurrogate(piece.last()))
        }
    }
}
