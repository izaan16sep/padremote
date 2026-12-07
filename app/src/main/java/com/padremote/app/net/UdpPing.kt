package com.padremote.app.net

import android.os.SystemClock
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.SocketException
import java.net.SocketTimeoutException
import java.nio.ByteBuffer

/**
 * UDP PING/PONG for the RTT readout (PLAN.md Section 4.1, M2).
 * One socket, one reused buffer: nothing is allocated per ping.
 */
class UdpPing(host: String, port: Int, private val session: Int) {
    private val socket = DatagramSocket().apply {
        connect(InetAddress.getByName(host), port)
        // Low-delay hint (Section 5.5). Harmless when the network ignores it.
        try {
            trafficClass = 0x10
        } catch (_: SocketException) {
            // Some stacks refuse; the RTT still works.
        }
    }
    private val buffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
    private val packet = DatagramPacket(ByteArray(Protocol.PACKET_SIZE), Protocol.PACKET_SIZE)
    private var seq = 0

    /** Sends one PING stamped [nowMs] and returns that stamp once its PONG arrives. */
    fun pingAndWait(nowMs: Long, timeoutMs: Int): Long? {
        Protocol.encodePing(buffer, seq, session, nowMs)
        seq = (seq + 1) and 0xFFFF

        packet.data = buffer.array()
        packet.length = Protocol.PACKET_SIZE
        socket.send(packet)

        val deadline = SystemClock.elapsedRealtime() + timeoutMs
        while (true) {
            val remaining = (deadline - SystemClock.elapsedRealtime()).toInt()
            if (remaining <= 0) return null
            socket.soTimeout = remaining
            try {
                packet.length = Protocol.PACKET_SIZE
                socket.receive(packet)
            } catch (_: SocketTimeoutException) {
                return null
            }
            val echoed = Protocol.decodePong(packet.data, packet.length, session)
            if (echoed == nowMs) return echoed
            // A late PONG from an earlier ping: ignore it and keep waiting.
        }
    }

    fun close() {
        try {
            socket.close()
        } catch (_: SocketException) {
            // Already closed.
        }
    }
}
