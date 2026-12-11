from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from padstudio.core import security


class SecurityPrimitiveTests(unittest.TestCase):
    def test_udp_mac_is_truncated_and_rejects_changes(self):
        key = security.new_udp_key()
        packet = b"authenticated test packet"
        mac = security.udp_mac(key, packet)
        self.assertEqual(len(mac), 4)
        self.assertTrue(security.verify_udp_mac(key, packet, mac))
        self.assertFalse(security.verify_udp_mac(key, packet + b"x", mac))
        self.assertFalse(security.verify_udp_mac(key, packet, mac + b"x"))

    def test_certificate_fingerprint_is_sha256_of_der_certificate(self):
        with tempfile.TemporaryDirectory() as temp:
            key_path, cert_path, fingerprint = security.generate_self_signed_certificate(
                Path(temp)
            )
            from cryptography import x509
            from cryptography.hazmat.primitives import serialization

            certificate = x509.load_pem_x509_certificate(cert_path.read_bytes())
            expected = hashlib.sha256(
                certificate.public_bytes(serialization.Encoding.DER)
            ).hexdigest().upper()
            self.assertEqual(fingerprint, expected)
            self.assertEqual(security.generate_self_signed_certificate(Path(temp)),
                             (key_path, cert_path, fingerprint))

    def test_old_token_store_format_is_not_loaded(self):
        from padserver.pairing import TokenStore

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "tokens.json"
            path.write_text('{"version":1,"tokens":[]}', encoding="utf-8")
            store = TokenStore(path)
            self.assertEqual(store.count(), 0)
            token = store.issue("phone")
            self.assertIsNotNone(store.verify(token))
            self.assertIsNone(store.verify(token, protocol_version=1))
            legacy_token = store.issue("legacy-phone", protocol_version=1)
            self.assertIsNotNone(store.verify(legacy_token, protocol_version=1))
            self.assertIsNone(store.verify(legacy_token, protocol_version=2))
            self.assertIn('"version": 2', path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
