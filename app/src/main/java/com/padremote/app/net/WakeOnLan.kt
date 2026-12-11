package com.padremote.app.net

import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress

object WakeOnLan {
    private val macPattern = Regex("^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")

    fun magicPacket(macAddress: String): ByteArray {
        require(macPattern.matches(macAddress)) { "Invalid MAC address" }
        val mac = macAddress.split(":").map { it.toInt(16).toByte() }
        return ByteArray(6) { 0xFF.toByte() } + ByteArray(16 * mac.size).also { packet ->
            repeat(16) { index ->
                mac.forEachIndexed { offset, value -> packet[index * 6 + offset] = value }
            }
        }
    }

    fun send(macAddress: String, broadcastAddress: String = "255.255.255.255"): Boolean =
        try {
            val packet = magicPacket(macAddress)
            DatagramSocket().use { socket ->
                socket.broadcast = true
                socket.send(
                    DatagramPacket(
                        packet, packet.size, InetAddress.getByName(broadcastAddress), 9,
                    ),
                )
            }
            true
        } catch (_: IllegalArgumentException) {
            false
        } catch (_: java.io.IOException) {
            false
        }
}
