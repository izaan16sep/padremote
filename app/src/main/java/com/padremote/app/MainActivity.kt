package com.padremote.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import com.padremote.app.data.PairedPcStore
import com.padremote.app.data.SettingsStore
import com.padremote.app.net.ConnectionHolder
import com.padremote.app.ui.AppScaffold
import com.padremote.app.ui.PadRemoteTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // C-13: the connection outlives this Activity, so the holder gets the app context.
        SettingsStore.attach(applicationContext)
        // M7: load the saved pairing before the holder decides whether to auto-reconnect.
        PairedPcStore.attach(applicationContext)
        ConnectionHolder.attach(applicationContext)
        lifecycle.addObserver(
            LifecycleEventObserver { _, event ->
                when (event) {
                    Lifecycle.Event.ON_START -> ConnectionHolder.setForeground(true)
                    Lifecycle.Event.ON_STOP -> ConnectionHolder.setForeground(false)
                    else -> Unit
                }
            },
        )
        setContent {
            PadRemoteTheme {
                AppScaffold()
            }
        }
    }
}
