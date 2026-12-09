package com.padremote.app.input

import com.padremote.app.Tunables

/**
 * Pure keyboard logic (M5, C-05: no android.* here, so it runs in JVM unit tests).
 *
 * The soft keyboard types into a hidden field that always holds [Tunables.KEYBOARD_SENTINEL].
 * Every change is compared with that sentinel: fewer characters means Backspace, extra
 * characters mean typed text. The phone only ever sends *taps* (a key press and release
 * in one message), so it never holds a key down; the server still releases held keys on
 * any drop (Section 4.2, `release_all`).
 */

/** What changed in the hidden field: [backspaces] deleted characters, then [typed] text. */
data class TextEdit(val backspaces: Int, val typed: String)

object TextDiff {
    /** Compares the field's previous text with its new text (common-prefix diff). */
    fun diff(previous: String, current: String): TextEdit {
        var prefix = 0
        val limit = minOf(previous.length, current.length)
        while (prefix < limit && previous[prefix] == current[prefix]) prefix++
        return TextEdit(backspaces = previous.length - prefix, typed = current.substring(prefix))
    }
}

/** The four sticky modifiers of the special-keys bar. Immutable, so the UI can hold it as state. */
data class ModifierState(
    val ctrl: Boolean = false,
    val alt: Boolean = false,
    val shift: Boolean = false,
    val win: Boolean = false,
) {
    val any: Boolean get() = ctrl || alt || shift || win

    fun toggle(name: String): ModifierState = when (name) {
        "ctrl" -> copy(ctrl = !ctrl)
        "alt" -> copy(alt = !alt)
        "shift" -> copy(shift = !shift)
        "win" -> copy(win = !win)
        else -> this
    }

    fun isOn(name: String): Boolean = when (name) {
        "ctrl" -> ctrl
        "alt" -> alt
        "shift" -> shift
        "win" -> win
        else -> false
    }

    /** Names in the order the server presses them. */
    fun names(): List<String> = buildList {
        if (ctrl) add("ctrl")
        if (alt) add("alt")
        if (shift) add("shift")
        if (win) add("win")
    }
}

/** One message for the PC's TCP channel. */
sealed interface KeyAction {
    data class Tap(val key: String, val mods: List<String> = emptyList()) : KeyAction
    data class Text(val text: String) : KeyAction

    /** The exact JSON line (Section 4.2). Typed text is never logged anywhere. */
    fun toLine(): String = when (this) {
        is Tap -> {
            val modsJson = mods.joinToString(",", "[", "]") { "\"${JsonText.escape(it)}\"" }
            """{"t":"key","k":"${JsonText.escape(key)}","s":"tap","mods":$modsJson}"""
        }
        is Text -> """{"t":"text","s":"${JsonText.escape(text)}"}"""
    }
}

/** Result of routing one field change: the messages to send, and whether sticky modifiers were used up. */
data class Routed(val actions: List<KeyAction>, val modifiersUsed: Boolean)

object KeyboardRouter {
    /**
     * Turns a field change into messages. While a modifier is latched, one plain ASCII
     * letter or digit becomes a shortcut (Ctrl + `c`); anything else is plain text and the
     * latch is dropped, so a modifier can never silently stay on.
     */
    fun route(edit: TextEdit, mods: ModifierState): Routed {
        val actions = ArrayList<KeyAction>()
        var used = false
        var pending = mods

        repeat(edit.backspaces) {
            actions.add(KeyAction.Tap("backspace", pending.names()))
            if (pending.any) used = true
            pending = ModifierState()
        }

        val typed = edit.typed
        if (typed.isNotEmpty()) {
            val shortcut = shortcutKey(typed)
            if (pending.any && shortcut != null) {
                actions.add(KeyAction.Tap(shortcut, pending.names()))
                used = true
            } else {
                for (piece in chunk(typed)) actions.add(KeyAction.Text(piece))
                if (pending.any) used = true
            }
        }
        return Routed(actions, used)
    }

    /** A single ASCII letter or digit, lower-cased, or a space; otherwise null. */
    fun shortcutKey(typed: String): String? {
        if (typed.length != 1) return null
        val c = typed[0]
        return when {
            c in 'a'..'z' || c in '0'..'9' -> c.toString()
            c in 'A'..'Z' -> c.lowercaseChar().toString()
            c == ' ' -> "space"
            else -> null
        }
    }

    /** Splits long text for the wire without cutting an emoji's surrogate pair in half. */
    fun chunk(text: String, max: Int = Tunables.TEXT_CHUNK_CHARS): List<String> {
        if (text.length <= max) return listOf(text)
        val pieces = ArrayList<String>()
        var start = 0
        while (start < text.length) {
            var end = minOf(start + max, text.length)
            if (end < text.length && Character.isHighSurrogate(text[end - 1])) end--
            pieces.add(text.substring(start, end))
            start = end
        }
        return pieces
    }
}

/** Minimal JSON string escaping, because `org.json` is only a stub in JVM tests (Section 9). */
object JsonText {
    fun escape(value: String): String {
        val out = StringBuilder(value.length + 8)
        for (c in value) {
            when {
                c == '"' -> out.append("\\\"")
                c == '\\' -> out.append("\\\\")
                c == '\n' -> out.append("\\n")
                c == '\r' -> out.append("\\r")
                c == '\t' -> out.append("\\t")
                c < ' ' -> out.append("\\u").append(String.format("%04x", c.code))
                else -> out.append(c)
            }
        }
        return out.toString()
    }
}
