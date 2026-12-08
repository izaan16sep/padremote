package com.padremote.app.net

import java.io.IOException
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.StandardSocketOptions
import java.nio.ByteBuffer
import java.nio.channels.DatagramChannel

/**
 * The one UDP socket for this session (C-07): MOVE and PING share it and share one
 * `seq` counter, so the server's per-session "is this newer?" check never sees two
 * counter families. Only the sender thread may call these methods.
 *
 * One reused ByteBuffer for sending, one for reading PONGs: no allocation per packet.
 */
class UdpSender(host: String, port: Int, val session: Int) {
    private val channel = DatagramChannel.open()
    private val sendBuffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
    private val recvBuffer = ByteBuffer.allocate(RECV_BUFFER_SIZE)
    private var seq = 0
    private var pingStamp = 0L

    init {
        channel.configureBlocking(false)
        channel.connect(InetSocketAddress(InetAddress.getByName(host), port))
        try {
            // Low-delay hint (Section 5.5). Harmless when the network ignores it.
            channel.setOption(StandardSocketOptions.IP_TOS, 0x10)
        } catch (_: Exception) {
            // Some stacks refuse the option; the socket still works.
        }
    }

    /** True from sending a PING until its PONG has been read. */
    val awaitingPong: Boolean get() = pingStamp != 0L

    fun sendMove(dx: Int, dy: Int) {
        Protocol.encodeMove(sendBuffer, seq, session, dx, dy)
        seq = (seq + 1) and 0xFFFF
        write()
    }

    fun sendPing(nowMs: Long) {
        pingStamp = nowMs
        Protocol.encodePing(sendBuffer, seq, session, nowMs)
        seq = (seq + 1) and 0xFFFF
        write()
    }

    /** Reads pending PONGs; returns the RTT in ms of the latest matching one, or -1. */
    fun pollPong(nowMs: Long): Int {
        if (pingStamp == 0L) return -1
        var rtt = -1
        while (true) {
            recvBuffer.clear()
            val length = try {
                channel.read(recvBuffer)
            } catch (_: IOException) {
                return rtt
            }
            if (length <= 0) return rtt
            val echoed = Protocol.decodePong(recvBuffer.array(), length, session)
            // The wire carries only the low 32 bits of the phone clock (Section 4.1).
            if (echoed != null && echoed == (pingStamp and 0xFFFFFFFFL)) {
                rtt = (nowMs - pingStamp).toInt().coerceAtLeast(0)
                pingStamp = 0L
            }
        }
    }

    fun close() {
        try {
            channel.close()
        } catch (_: IOException) {
            // Already closed.
        }
    }

    private fun write() {
        try {
            while (sendBuffer.hasRemaining()) {
                if (channel.write(sendBuffer) <= 0) break
            }
        } catch (_: IOException) {
            // A dropped datagram is fine: the next MOVE supersedes it (Section 4.1).
        }
    }

    private companion object {
        const val RECV_BUFFER_SIZE = 64
    }
}
