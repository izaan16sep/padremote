package com.padremote.app.perf

/**
 * Pure checklist logic for the Performance setup screen (C-13, Section 7.6).
 * No android.* imports: the screen reads the system values into a [PerfSnapshot] and
 * this object only decides the tick, the cross and the sentence, so it is JVM-testable.
 */
enum class PerfState { OK, FAIL, UNKNOWN }

enum class PerfRowId { BATTERY, NOTIFICATIONS, BATTERY_SAVER, DATA_SAVER, AUTOSTART, WIFI }

enum class PerfFix {
    REQUEST_IGNORE_BATTERY,
    REQUEST_NOTIFICATIONS,
    OPEN_BATTERY_SAVER,
    OPEN_DATA_SAVER,
    OPEN_AUTOSTART,
    OPEN_WIFI,
}

data class PerfRow(
    val id: PerfRowId,
    val label: String,
    val sentence: String,
    val state: PerfState,
    val fix: PerfFix,
)

/** What the screen read from the system; [band] is "2.4 GHz", "5 GHz", "6 GHz" or "—". */
data class PerfSnapshot(
    val ignoringBatteryOptimizations: Boolean,
    val notificationsAllowed: Boolean,
    val batterySaverOn: Boolean,
    val dataSaverRestricted: Boolean,
    val band: String,
    val linkSpeedMbps: Int,
)

object PerformanceCheck {
    fun rows(snapshot: PerfSnapshot): List<PerfRow> = listOf(
        PerfRow(
            PerfRowId.BATTERY,
            "Battery",
            "Allow PadRemote to always run",
            if (snapshot.ignoringBatteryOptimizations) PerfState.OK else PerfState.FAIL,
            PerfFix.REQUEST_IGNORE_BATTERY,
        ),
        PerfRow(
            PerfRowId.NOTIFICATIONS,
            "Notifications",
            "Allow notifications so you can see the connection",
            if (snapshot.notificationsAllowed) PerfState.OK else PerfState.FAIL,
            PerfFix.REQUEST_NOTIFICATIONS,
        ),
        PerfRow(
            PerfRowId.BATTERY_SAVER,
            "Battery saver",
            "Turn battery saver off while you use PadRemote",
            if (snapshot.batterySaverOn) PerfState.FAIL else PerfState.OK,
            PerfFix.OPEN_BATTERY_SAVER,
        ),
        PerfRow(
            PerfRowId.DATA_SAVER,
            "Data Saver",
            "Let PadRemote use data in the background",
            if (snapshot.dataSaverRestricted) PerfState.FAIL else PerfState.OK,
            PerfFix.OPEN_DATA_SAVER,
        ),
        PerfRow(
            PerfRowId.AUTOSTART,
            "Autostart",
            "On some phones, set PadRemote to Autostart / No restrictions.",
            PerfState.UNKNOWN,
            PerfFix.OPEN_AUTOSTART,
        ),
        wifiRow(snapshot),
    )

    private fun wifiRow(snapshot: PerfSnapshot): PerfRow {
        val speed = if (snapshot.linkSpeedMbps >= 0) "${snapshot.linkSpeedMbps} Mbps" else "speed unknown"
        val state = when (snapshot.band) {
            "2.4 GHz" -> PerfState.FAIL
            "5 GHz", "6 GHz" -> PerfState.OK
            else -> PerfState.UNKNOWN
        }
        val sentence = when (state) {
            PerfState.FAIL -> "Use the 5 GHz Wi-Fi for the best speed"
            else -> "Wi-Fi ${snapshot.band} · $speed"
        }
        return PerfRow(
            PerfRowId.WIFI,
            "Wi-Fi",
            sentence,
            state,
            PerfFix.OPEN_WIFI,
        )
    }
}
