package com.padremote.app.data

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.padremote.app.Tunables
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

private val Context.pairedDataStore: DataStore<Preferences> by preferencesDataStore("paired_pc")

/**
 * M7: one paired PC, saved in DataStore (Section 4.3). The token is a secret issued by
 * the PC after PIN pairing; the PC name and last IP make reconnecting fast. A revoked
 * token is cleared but the name and IP stay, so the retry loop can still name the PC and
 * the pairing message can say which PC refused the phone.
 */
data class PairedPc(
    val token: String?,
    val pcName: String,
    val lastIp: String,
    val port: Int,
    val fingerprint: String?,
    val wakeMacs: List<String> = emptyList(),
) {
    val canReconnect: Boolean
        get() = !token.isNullOrBlank() && lastIp.isNotBlank() && !fingerprint.isNullOrBlank()
}

object PairedPcStore {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val tokenKey = stringPreferencesKey("token")
    private val nameKey = stringPreferencesKey("pc_name")
    private val ipKey = stringPreferencesKey("last_ip")
    private val portKey = intPreferencesKey("port")
    private val fingerprintKey = stringPreferencesKey("tls_fingerprint")
    private val wakeMacsKey = stringPreferencesKey("wake_macs")

    private val _paired = MutableStateFlow<PairedPc?>(null)
    val paired: StateFlow<PairedPc?> = _paired.asStateFlow()

    private var store: DataStore<Preferences>? = null

    /** Call once from MainActivity, before ConnectionHolder.attach. */
    fun attach(context: Context) {
        if (store != null) return
        val dataStore = context.applicationContext.pairedDataStore
        store = dataStore
        scope.launch {
            try {
                val saved = dataStore.data.first()
                val ip = saved[ipKey].orEmpty()
                val name = saved[nameKey].orEmpty()
                if (ip.isNotBlank() || name.isNotBlank()) {
                    _paired.value = PairedPc(
                        token = saved[tokenKey],
                        pcName = name.ifBlank { "PC" },
                        lastIp = ip,
                        port = saved[portKey] ?: Tunables.TCP_PORT,
                        fingerprint = saved[fingerprintKey],
                        wakeMacs = parseMacs(saved[wakeMacsKey].orEmpty()),
                    )
                }
            } catch (_: Exception) {
                // Unreadable store: behave as unpaired, never crash.
            }
        }
    }

    /** A successful PIN pairing supplied [token]; the PC name and IP are the newest. */
    fun save(
        pcName: String,
        lastIp: String,
        port: Int,
        token: String,
        fingerprint: String,
        wakeMacs: List<String> = _paired.value?.wakeMacs.orEmpty(),
    ) {
        val cleanToken = token.trim()
        if (cleanToken.isEmpty() || lastIp.isBlank() || fingerprint.length != 64) return
        val value = PairedPc(
            cleanToken, pcName.ifBlank { "PC" }, lastIp, port, fingerprint,
            parseMacs(wakeMacs.joinToString(",")),
        )
        _paired.value = value
        write(value)
    }

    /** A successful reconnect may land on a new IP from discovery. */
    fun updateLastIp(lastIp: String, port: Int) {
        val current = _paired.value ?: return
        if (lastIp.isBlank()) return
        if (current.lastIp == lastIp && current.port == port) return
        val value = current.copy(lastIp = lastIp, port = port)
        _paired.value = value
        write(value)
    }

    /** The PC forgot this phone (or the token is wrong): keep the name/IP, drop the token. */
    fun clearToken() {
        val current = _paired.value ?: return
        val value = current.copy(token = null)
        _paired.value = value
        write(value)
    }

    /** Used by tests and a future "unpair" button: remove everything. */
    fun forget() {
        _paired.value = null
        val dataStore = store ?: return
        scope.launch {
            try {
                dataStore.edit { it.clear() }
            } catch (_: Exception) {
                // The in-memory copy is gone; the file is retried on the next change.
            }
        }
    }

    private fun write(value: PairedPc) {
        val dataStore = store ?: return
        scope.launch {
            try {
                dataStore.edit {
                    it[nameKey] = value.pcName
                    it[ipKey] = value.lastIp
                    it[portKey] = value.port
                    value.fingerprint?.let { fingerprint -> it[fingerprintKey] = fingerprint }
                    if (value.wakeMacs.isEmpty()) it.remove(wakeMacsKey)
                    else it[wakeMacsKey] = value.wakeMacs.joinToString(",")
                    val token = value.token
                    if (token.isNullOrBlank()) it.remove(tokenKey) else it[tokenKey] = token
                }
            } catch (_: Exception) {
                // The session keeps working; the next change tries again.
            }
        }
    }

    private fun parseMacs(value: String): List<String> =
        value.split(",")
            .map { it.trim().uppercase() }
            .filter { it.matches(Regex("^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$")) }
            .distinct()
            .take(16)
}
