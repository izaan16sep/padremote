package com.padremote.app.perf

/**
 * Whether the app is in the foreground and whether the screen is on (C-13).
 * Written by MainActivity (foreground) and the ConnectionService screen receiver (screen);
 * read by the sender thread and the locks. No android.* imports, so it is easy to test.
 */
object AppVisibility {
    @Volatile
    var foreground: Boolean = true
        private set

    @Volatile
    var screenOn: Boolean = true
        private set

    /** The service installs this while it runs so it can re-read the locks. */
    @Volatile
    var listener: (() -> Unit)? = null

    fun setForeground(value: Boolean) {
        if (foreground == value) return
        foreground = value
        listener?.invoke()
    }

    fun setScreenOn(value: Boolean) {
        if (screenOn == value) return
        screenOn = value
        listener?.invoke()
    }
}
