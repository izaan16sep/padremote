package com.padremote.app.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** M7: QR parsing and token-vs-PIN choice (pure Kotlin, C-05). */
class PairingLogicTest {
    @Test
    fun parses_the_pc_qr_code() {
        val offer = PairingLogic.parseOffer(
            "padremote://pair?host=192.168.43.5&port=48650&pin=123456" +
                "&name=My%20PC&fp=0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
        )
        assertEquals("192.168.43.5", offer?.host)
        assertEquals(48650, offer?.port)
        assertEquals("123456", offer?.pin)
        assertEquals("My PC", offer?.name)
        assertEquals(
            "0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF",
            offer?.fingerprint,
        )
    }

    @Test
    fun a_missing_port_uses_the_default() {
        val offer = PairingLogic.parseOffer(
            "padremote://pair?host=192.168.1.9&pin=654321" +
                "&fp=0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
        )
        assertEquals(48650, offer?.port)
    }

    @Test
    fun rejects_text_that_is_not_a_padremote_offer() {
        assertNull(PairingLogic.parseOffer(null))
        assertNull(PairingLogic.parseOffer(""))
        assertNull(PairingLogic.parseOffer("hello"))
        assertNull(PairingLogic.parseOffer("https://pair?host=192.168.1.9&pin=654321"))
        assertNull(PairingLogic.parseOffer("padremote://wrong?host=192.168.1.9&pin=654321"))
        assertNull(PairingLogic.parseOffer("padremote://pair?pin=654321"))
        assertNull(PairingLogic.parseOffer("padremote://pair?host=192.168.1.9"))
    }

    @Test
    fun rejects_bad_pins_ports_and_hosts() {
        assertNull(PairingLogic.parseOffer("padremote://pair?host=192.168.1.9&pin=12345"))
        assertNull(PairingLogic.parseOffer("padremote://pair?host=192.168.1.9&pin=12345a"))
        assertNull(PairingLogic.parseOffer("padremote://pair?host=192.168.1.9&pin=123456&port=0"))
        assertNull(PairingLogic.parseOffer("padremote://pair?host=192.168.1.9&pin=123456&port=70000"))
        assertNull(PairingLogic.parseOffer("padremote://pair?host=&pin=123456"))
        assertNull(PairingLogic.parseOffer("padremote://pair?host=a%20b&pin=123456"))
    }

    @Test
    fun token_wins_over_pin() {
        val credential = PairingLogic.credential("  abc123  ", "123456")
        assertTrue(credential is Credential.Token)
        assertEquals("abc123", (credential as Credential.Token).value)
    }

    @Test
    fun the_pin_is_the_fallback_when_there_is_no_token() {
        val credential = PairingLogic.credential(null, " 123456 ")
        assertTrue(credential is Credential.Pin)
        assertEquals("123456", (credential as Credential.Pin).value)
    }

    @Test
    fun no_usable_credential_means_no_connect() {
        assertNull(PairingLogic.credential(null, null))
        assertNull(PairingLogic.credential("", ""))
        assertNull(PairingLogic.credential(null, "12345"))
        assertNull(PairingLogic.credential(null, "abcdef"))
    }

    @Test
    fun pin_shape_is_exactly_six_digits() {
        assertTrue(PairingLogic.isPin("123456"))
        assertTrue(!PairingLogic.isPin("12345"))
        assertTrue(!PairingLogic.isPin("1234567"))
        assertTrue(!PairingLogic.isPin("12345x"))
    }

    @Test
    fun fingerprint_normalization_accepts_colons_but_requires_sha256_hex() {
        assertEquals(
            "0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF",
            PairingLogic.normalizeFingerprint(
                "01:23:45:67:89:ab:cd:ef:01:23:45:67:89:ab:cd:ef:" +
                    "01:23:45:67:89:ab:cd:ef:01:23:45:67:89:ab:cd:ef",
            ),
        )
        assertNull(PairingLogic.normalizeFingerprint("012345"))
        assertNull(
            PairingLogic.parseOffer(
                "padremote://pair?host=192.168.1.9&pin=654321",
            ),
        )
    }
}
