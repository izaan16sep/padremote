package com.padremote.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.padremote.app.ui.AppScaffold
import com.padremote.app.ui.PadRemoteTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            PadRemoteTheme {
                AppScaffold()
            }
        }
    }
}
