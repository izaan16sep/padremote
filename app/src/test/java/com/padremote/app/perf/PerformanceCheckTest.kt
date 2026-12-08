package com.padremote.app.perf

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** C-13: checklist ticks, crosses and sentences, with no android.* on the classpath. */
class PerformanceCheckTest {

    private fun snapshot(
        ignoringBattery: Boolean = true,
        notifications: Boolean = true,
        saver: Boolean = false,
        dataSaver: Boolean = false,
        band: String = "5 GHz",
        linkMbps: Int = 866,
    ) = PerfSnapshot(ignoringBattery, notifications, saver, dataSaver, band, linkMbps)

    private fun rows(snapshot: PerfSnapshot) = PerformanceCheck.rows(snapshot)

    private fun row(snapshot: PerfSnapshot, id: PerfRowId) = rows(snapshot).first { it.id == id }

    @Test
    fun everyRowHasTheSpecifiedFix() {
        val expected = mapOf(
            PerfRowId.BATTERY to PerfFix.REQUEST_IGNORE_BATTERY,
            PerfRowId.NOTIFICATIONS to PerfFix.REQUEST_NOTIFICATIONS,
            PerfRowId.BATTERY_SAVER to PerfFix.OPEN_BATTERY_SAVER,
            PerfRowId.DATA_SAVER to PerfFix.OPEN_DATA_SAVER,
            PerfRowId.AUTOSTART to PerfFix.OPEN_AUTOSTART,
            PerfRowId.WIFI to PerfFix.OPEN_WIFI,
        )
        rows(snapshot()).forEach { assertEquals(expected[it.id], it.fix) }
    }

    @Test
    fun aHealthyPhoneIsAllGreenExceptAutostart() {
        val snapshot = snapshot()
        assertEquals(PerfState.OK, row(snapshot, PerfRowId.BATTERY).state)
        assertEquals(PerfState.OK, row(snapshot, PerfRowId.NOTIFICATIONS).state)
        assertEquals(PerfState.OK, row(snapshot, PerfRowId.BATTERY_SAVER).state)
        assertEquals(PerfState.OK, row(snapshot, PerfRowId.DATA_SAVER).state)
        assertEquals(PerfState.UNKNOWN, row(snapshot, PerfRowId.AUTOSTART).state)
        assertEquals(PerfState.OK, row(snapshot, PerfRowId.WIFI).state)
    }

    @Test
    fun everyProblemTurnsRed() {
        val snapshot = snapshot(
            ignoringBattery = false,
            notifications = false,
            saver = true,
            dataSaver = true,
            band = "2.4 GHz",
        )
        assertEquals(PerfState.FAIL, row(snapshot, PerfRowId.BATTERY).state)
        assertEquals(PerfState.FAIL, row(snapshot, PerfRowId.NOTIFICATIONS).state)
        assertEquals(PerfState.FAIL, row(snapshot, PerfRowId.BATTERY_SAVER).state)
        assertEquals(PerfState.FAIL, row(snapshot, PerfRowId.DATA_SAVER).state)
        assertEquals(PerfState.FAIL, row(snapshot, PerfRowId.WIFI).state)
    }

    @Test
    fun twentyFourGhzGetsThePlainSpeedSentence() {
        val wifi = row(snapshot(band = "2.4 GHz"), PerfRowId.WIFI)
        assertEquals("Use the 5 GHz Wi-Fi for the best speed", wifi.sentence)
    }

    @Test
    fun wifiRowShowsBandAndLinkSpeed() {
        val wifi = row(snapshot(band = "5 GHz", linkMbps = 866), PerfRowId.WIFI)
        assertTrue(wifi.sentence.contains("5 GHz"))
        assertTrue(wifi.sentence.contains("866 Mbps"))
    }

    @Test
    fun unknownWifiIsNotAFailure() {
        val wifi = row(snapshot(band = "—", linkMbps = -1), PerfRowId.WIFI)
        assertEquals(PerfState.UNKNOWN, wifi.state)
        assertTrue(wifi.sentence.contains("—"))
        assertTrue(wifi.sentence.contains("speed unknown"))
    }

    @Test
    fun autostartAlwaysExplainsTheVendorScreen() {
        val autostart = row(snapshot(), PerfRowId.AUTOSTART)
        assertEquals(PerfState.UNKNOWN, autostart.state)
        assertEquals(
            "On some phones, set PadRemote to Autostart / No restrictions.",
            autostart.sentence,
        )
    }

    @Test
    fun rowsComeInScreenOrder() {
        assertEquals(
            listOf(
                PerfRowId.BATTERY,
                PerfRowId.NOTIFICATIONS,
                PerfRowId.BATTERY_SAVER,
                PerfRowId.DATA_SAVER,
                PerfRowId.AUTOSTART,
                PerfRowId.WIFI,
            ),
            rows(snapshot()).map { it.id },
        )
    }
}
