package com.padremote.app.net

import java.io.IOException
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager

/** TLS trust is restricted to the SHA-256 leaf certificate fingerprint from the pairing QR. */
internal object PinnedTls {
    fun createSocket(fingerprint: String): SSLSocket {
        val normalized = PairingLogic.normalizeFingerprint(fingerprint)
            ?: throw IOException("The PC certificate fingerprint is missing or invalid.")
        val expected = ByteArray(normalized.length / 2) { index ->
            normalized.substring(index * 2, index * 2 + 2).toInt(16).toByte()
        }
        val trustManager = object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                throw CertificateException("Client certificates are not accepted.")
            }

            override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                val certificate = chain?.firstOrNull()
                    ?: throw CertificateException("The PC did not provide a certificate.")
                certificate.checkValidity()
                val actual = MessageDigest.getInstance("SHA-256").digest(certificate.encoded)
                if (!MessageDigest.isEqual(expected, actual)) {
                    throw CertificateException("The PC certificate does not match the paired fingerprint.")
                }
            }

            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
        }
        val context = SSLContext.getInstance("TLS")
        context.init(null, arrayOf<TrustManager>(trustManager), SecureRandom())
        val socket = context.socketFactory.createSocket() as SSLSocket
        val enabled = socket.supportedProtocols.filter { it == "TLSv1.3" || it == "TLSv1.2" }
        if (enabled.isEmpty()) {
            socket.close()
            throw IOException("This Android device does not support TLS 1.2 or newer.")
        }
        socket.enabledProtocols = enabled.toTypedArray()
        return socket
    }
}
