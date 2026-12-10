package com.padremote.app

/**
 * Every tunable number on the phone lives here (rule 10, PLAN.md Section 11).
 * M3 uses the speed curve values; M4 uses the gesture and scroll values.
 */
object Tunables {
    const val SEND_HZ = 125

    const val SPEED_BASE_SLOW = 0.8f
    const val SPEED_BASE_NORMAL = 1.3f
    const val SPEED_BASE_FAST = 1.8f
    const val SPEED_BASE_FASTER = 2.6f

    const val ACCEL_A = 2.0f
    const val V0 = 0.05f            // dp per ms
    const val V1 = 1.2f             // dp per ms
    const val V_SMOOTH = 0.5f

    const val TAP_MAX_MS = 250L
    const val TAP_SLOP_DP = 8f
    const val LONGPRESS_MS = 400L

    const val SCROLL_UNITS_PER_DP = 6f
    const val SCROLL_SLOW = 0.6f
    const val SCROLL_NORMAL = 1.0f
    const val SCROLL_FAST = 1.6f
    const val NATURAL_SCROLL = true
    const val AXIS_LOCK_MS = 80L
    const val INERTIA_FRICTION = 0.95f
    const val INERTIA_MIN_UNITS = 1.0f
    const val MAX_SCROLL_UNITS = 32767
    const val SCROLL_STALL_UNITS = 2000f

    const val HEARTBEAT_S = 2
    const val TIMEOUT_S = 6

    // --- Pad movement (M3, C-08) ---
    const val PC_PX_PER_DP = 1.0f      // dp of finger travel -> logical px on the PC
    const val MAX_AXIS_PX = 32767      // C-08 clamp, magnitude per axis
    const val STALL_PX = 2000f         // one accumulated tick above this is a stall, not a move
    const val TICK_MIN_MS = 1f
    const val TICK_MAX_MS = 100f
    const val NOMINAL_TICK_MS = 8f     // 1000 / SEND_HZ, used on the first tick after a park
    const val IDLE_PARK_NS = 1_000_000_000L

    // --- Idle keepalive and RTT (M3, C-12) ---
    const val KEEPALIVE_MS = 50L       // foreground PING interval while connected
    const val KEEPALIVE_MIN_MS = 20L   // debug Tuning slider bounds
    const val KEEPALIVE_MAX_MS = 1000L
    const val RTT_PILL_MIN_MS = 250L   // status pill refreshes at most 4 times a second
    const val RTT_WINDOW = 20          // RttStats keeps this many samples

    // --- Performance mode (M3, C-13) ---
    // Quality and low latency rank above battery: keep the radio awake while connected.
    const val PERFORMANCE_MODE = true
    const val BG_KEEPALIVE_MS = 100L   // background / screen off PING interval

    // --- Keyboard (M5, Section 7.1) ---
    // The hidden text field always holds this one invisible character, so Backspace on an
    // "empty" field still produces a change we can see. It is never sent to the PC.
    const val KEYBOARD_SENTINEL = "\u200B"
    const val KEY_REPEAT_DELAY_MS = 400L   // hold an arrow / Del this long, then repeat
    const val KEY_REPEAT_MS = 60L
    const val TEXT_CHUNK_CHARS = 256       // one `text` line never carries more than this

    // --- PC tab (M6, Section 7.2) ---
    const val STAT_AMBER_PERCENT = 80      // tile turns amber at this percent or more
    const val STAT_RED_PERCENT = 92        // ...and red at this or more
    const val POWER_DELAY_S = 30           // same as the server's config.POWER_DELAY_S
    const val HOLD_MS = 1000L              // press-and-hold time for Restart / Shutdown
    const val BANNER_TICK_MS = 250L        // how often the cancel banner redraws
    const val DEFAULT_TRACKPAD_INDEX = 1   // Normal
    const val DEFAULT_SCROLL_INDEX = 1     // Normal

    // --- Connection (M2, Section 4) ---
    const val TCP_PORT = 48650
    const val UDP_PORT = 48651          // fallback until the welcome says otherwise
    const val PIN_DIGITS = 6            // same as the server's config.PIN_DIGITS
    const val CONNECT_TIMEOUT_MS = 5000
    const val RTT_INTERVAL_MS = 1000L
    const val RTT_TIMEOUT_MS = 1000

    // --- Pairing and auto-reconnect (M7, Section 4.3) ---
    const val RECONNECT_MIN_MS = 1000L      // first retry: about 1 s
    const val RECONNECT_STEP_MS = 1000L     // grows by a second per failed attempt
    const val RECONNECT_MAX_MS = 5000L      // ...and stays at 5 s
    const val RECONNECT_DISCOVERY_AFTER = 3 // after this many tries, ask NSD too
    const val DISCOVERY_TIMEOUT_MS = 3500L
    const val NSD_SERVICE_TYPE = "_padremote._tcp."

    // --- Now tab (M8, Section 7.3) ---
    const val LOCK_SCREEN_MEDIA_DEFAULT = true   // Section 7.2: PC music on the lock screen
}

/**
 * Live copy of the tunables the debug Tuning screen can change (C-09).
 * The sender thread reads these once per tick; @Volatile keeps that cheap and safe.
 */
object Tuning {
    @Volatile var speedBase: Float = Tunables.SPEED_BASE_NORMAL
    @Volatile var accelA: Float = Tunables.ACCEL_A
    @Volatile var v0: Float = Tunables.V0
    @Volatile var v1: Float = Tunables.V1
    @Volatile var sendHz: Int = Tunables.SEND_HZ
    @Volatile var keepaliveMs: Long = Tunables.KEEPALIVE_MS
    @Volatile var scrollMultiplier: Float = Tunables.SCROLL_NORMAL
    @Volatile var naturalScroll: Boolean = Tunables.NATURAL_SCROLL
}
