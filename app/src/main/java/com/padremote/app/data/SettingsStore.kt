package com.padremote.app.data

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.padremote.app.Tunables
import com.padremote.app.Tuning
import com.padremote.app.pc.SpeedOptions
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

private val Context.settingsDataStore: DataStore<Preferences> by preferencesDataStore("settings")

/**
 * PC-tab settings (Section 7.2) are saved in DataStore. Speed changes update [Tuning] at
 * once, then settings are written to disk off the main thread.
 */
object SettingsStore {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val trackpadKey = intPreferencesKey("trackpad_speed")
    private val scrollKey = intPreferencesKey("scroll_speed")
    private val lockScreenMediaKey = booleanPreferencesKey("lock_screen_media")

    private val _trackpad = MutableStateFlow(Tunables.DEFAULT_TRACKPAD_INDEX)
    private val _scroll = MutableStateFlow(Tunables.DEFAULT_SCROLL_INDEX)
    private val _lockScreenMedia = MutableStateFlow(Tunables.LOCK_SCREEN_MEDIA_DEFAULT)
    val trackpad: StateFlow<Int> = _trackpad.asStateFlow()
    val scroll: StateFlow<Int> = _scroll.asStateFlow()
    val lockScreenMedia: StateFlow<Boolean> = _lockScreenMedia.asStateFlow()

    private var store: DataStore<Preferences>? = null

    /** Call once from MainActivity: loads the saved choices and applies them to [Tuning]. */
    fun attach(context: Context) {
        if (store != null) return
        val dataStore = context.applicationContext.settingsDataStore
        store = dataStore
        scope.launch {
            try {
                val saved = dataStore.data.first()
                applyTrackpad(saved[trackpadKey] ?: Tunables.DEFAULT_TRACKPAD_INDEX)
                applyScroll(saved[scrollKey] ?: Tunables.DEFAULT_SCROLL_INDEX)
                applyLockScreenMedia(
                    saved[lockScreenMediaKey] ?: Tunables.LOCK_SCREEN_MEDIA_DEFAULT
                )
            } catch (_: Exception) {
                // Unreadable settings file: keep the defaults, never crash.
            }
        }
    }

    fun setTrackpad(index: Int) {
        applyTrackpad(index)
        save(trackpadKey, _trackpad.value)
    }

    fun setScroll(index: Int) {
        applyScroll(index)
        save(scrollKey, _scroll.value)
    }

    fun setLockScreenMedia(enabled: Boolean) {
        applyLockScreenMedia(enabled)
        val dataStore = store ?: return
        scope.launch {
            try {
                dataStore.edit { it[lockScreenMediaKey] = enabled }
            } catch (_: Exception) {
                // The choice still applies for this run.
            }
        }
    }

    private fun applyTrackpad(index: Int) {
        val clamped = SpeedOptions.clampTrackpad(index)
        _trackpad.value = clamped
        Tuning.speedBase = SpeedOptions.speedBase(clamped)
    }

    private fun applyScroll(index: Int) {
        val clamped = SpeedOptions.clampScroll(index)
        _scroll.value = clamped
        Tuning.scrollMultiplier = SpeedOptions.scrollMultiplier(clamped)
    }

    private fun applyLockScreenMedia(enabled: Boolean) {
        _lockScreenMedia.value = enabled
    }

    private fun save(key: Preferences.Key<Int>, value: Int) {
        val dataStore = store ?: return
        scope.launch {
            try {
                dataStore.edit { it[key] = value }
            } catch (_: Exception) {
                // The choice still applies for this run.
            }
        }
    }
}
