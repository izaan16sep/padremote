package com.padremote.app.net

import java.io.IOException
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.StandardSocketOptions
import java.nio.ByteBuffer
import java.nio.channels.DatagramChannel
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/**
 * The one UDP socket for this session (C-07): MOVE, SCROLL and PING share it and share one
 * `seq` counter, so the server's per-session "is this newer?" check never sees two
 * counter families. Only the sender thread may call these methods.
 *
 * One reused ByteBuffer for sending, one for reading PONGs: no allocation per packet.
 */
class UdpSender(host: String, port: Int, val session: Int, udpKey: ByteArray) {
    private val channel = DatagramChannel.open()
    private val sendBuffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
    private val recvBuffer = ByteBuffer.allocate(RECV_BUFFER_SIZE)
    private val mac = Mac.getInstance("HmacSHA256")
    private val macBuffer = ByteArray(HMAC_BYTES)
    private var seq = 0

    init {
        require(udpKey.size == UDP_KEY_BYTES) { "UDP authentication key must be 32 bytes." }
        mac.init(SecretKeySpec(udpKey, "HmacSHA256"))
        channel.configureBlocking(false)
        channel.connect(InetSocketAddress(InetAddress.getByName(host), port))
        try {
            // Low-delay hint (Section 5.5). Harmless when the network ignores it.
            channel.setOption(StandardSocketOptions.IP_TOS, 0x10)
        } catch (_: Exception) {
            // Some stacks refuse the option; the socket still works.
        }
    }

    fun sendMove(dx: Int, dy: Int) {
        Protocol.encodeMove(sendBuffer, seq, session, dx, dy)
        seq = (seq + 1) and 0xFFFF
        write()
    }

    fun sendScroll(dx: Int, dy: Int) {
        Protocol.encodeScroll(sendBuffer, seq, session, dx, dy)
        seq = (seq + 1) and 0xFFFF
        write()
    }

    fun sendPing(nowMs: Long) {
        Protocol.encodePing(sendBuffer, seq, session, nowMs)
        seq = (seq + 1) and 0xFFFF
        write()
    }

    /**
     * Reads pending PONGs and writes each RTT (ms) into [out] (C-12). Returns how many
     * were read. Stateless: each PONG is matched to the stamp it echoes, so several
     * pings may be in flight and a slow PONG is not ignored.
     */
    fun pollPongs(nowMs: Long, out: IntArray): Int {
        var count = 0
        while (count < out.size) {
            recvBuffer.clear()
            val length = try {
                channel.read(recvBuffer)
            } catch (_: IOException) {
                return count
            }
            if (length <= 0) return count
            val echoed = Protocol.decodePong(
                recvBuffer.array(), length, session, mac, macBuffer,
            ) ?: continue
            out[count++] = RttMath.rttMs(nowMs, echoed)
        }
        return count
    }

    fun close() {
        try {
            channel.close()
        } catch (_: IOException) {
            // Already closed.
        }
    }

    private fun write() {
        Protocol.appendMac(sendBuffer, mac, macBuffer)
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
        const val UDP_KEY_BYTES = 32
        const val HMAC_BYTES = 32
    }
}
