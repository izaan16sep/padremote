package com.padremote.app.net

import com.padremote.app.Tunables
import java.net.URI
import java.net.URLDecoder

/** One scanned (or typed) pairing offer. */
data class PairingOffer(
    val host: String,
    val port: Int,
    val pin: String,
    val name: String?,
    val fingerprint: String,
)

/** What a hello sends: a token from an earlier pairing, or the PIN for the first one. */
sealed interface Credential {
    data class Token(val value: String) : Credential
    data class Pin(val value: String) : Credential
}

/**
 * M7 pairing rules, pure Kotlin (no `android.*` imports, C-05). The QR payload is
 * built by the PC: `padremote://pair?host=..&port=..&pin=..&name=..&fp=<SHA-256>`.
 */
object PairingLogic {
    private const val SCHEME = "padremote"
    private const val AUTHORITY = "pair"
    private val HOST_PATTERN = Regex("^[A-Za-z0-9][A-Za-z0-9.-]{0,252}$")

    /** Parses a scanned QR value; null when it is not a complete PadRemote offer. */
    fun parseOffer(raw: String?): PairingOffer? {
        val text = raw?.trim().orEmpty()
        if (text.isEmpty()) return null
        return try {
            val uri = URI(text)
            if (!SCHEME.equals(uri.scheme, ignoreCase = true)) return null
            if (!AUTHORITY.equals(uri.host, ignoreCase = true)) return null
            val params = parseQuery(uri.rawQuery)
            val host = params["host"] ?: return null
            val pin = params["pin"] ?: return null
            val fingerprint = normalizeFingerprint(params["fp"]) ?: return null
            val port = params["port"]?.toIntOrNull() ?: Tunables.TCP_PORT
            if (!HOST_PATTERN.matches(host)) return null
            if (port !in 1..65535) return null
            if (!isPin(pin)) return null
            PairingOffer(
                host, port, pin, params["name"]?.takeIf { it.isNotBlank() }, fingerprint,
            )
        } catch (_: Exception) {
            null
        }
    }

    /**
     * Token first, PIN as the fallback (the user typed it, or the token was revoked and
     * the pairing screen is open). Null when neither is usable.
     */
    fun credential(token: String?, pin: String?): Credential? {
        val cleanToken = token?.trim().orEmpty()
        if (cleanToken.isNotEmpty()) return Credential.Token(cleanToken)
        val cleanPin = pin?.trim().orEmpty()
        if (!isPin(cleanPin)) return null
        return Credential.Pin(cleanPin)
    }

    fun isPin(value: String): Boolean =
        value.length == Tunables.PIN_DIGITS && value.all { it.isDigit() }

    fun normalizeFingerprint(value: String?): String? {
        val normalized = value?.filterNot { it == ':' || it.isWhitespace() }
            ?.uppercase()
            ?: return null
        return normalized.takeIf { it.length == 64 && it.all { char -> char in "0123456789ABCDEF" } }
    }

    private fun parseQuery(raw: String?): Map<String, String> {
        if (raw.isNullOrEmpty()) return emptyMap()
        val result = HashMap<String, String>()
        for (part in raw.split('&')) {
            if (part.isEmpty()) continue
            val cut = part.indexOf('=')
            if (cut <= 0) continue
            val key = URLDecoder.decode(part.substring(0, cut), "UTF-8")
            val value = URLDecoder.decode(part.substring(cut + 1), "UTF-8")
            result[key] = value
        }
        return result
    }
}
