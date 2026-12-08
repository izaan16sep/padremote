package com.padremote.app.ui

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper

/** Finds the Activity behind a Compose context wrapper (shared by Pad and Performance). */
internal fun Context.findActivity(): Activity? {
    var current: Context? = this
    while (current is ContextWrapper) {
        if (current is Activity) return current
        current = current.baseContext
    }
    return null
}
