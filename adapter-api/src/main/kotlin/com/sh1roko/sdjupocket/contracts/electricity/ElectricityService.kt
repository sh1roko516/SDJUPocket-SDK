package com.sh1roko.sdjupocket.contracts.electricity

import com.sh1roko.sdjupocket.data.model.ElecReading
import java.time.LocalDate

/** Background and widget reads never need a remote client or a full history scan. */
interface ElectricityLocal {
    fun latest(room: String, today: LocalDate): ElecReading?
    fun recent(room: String, today: LocalDate): List<ElecReading>
}

/** A request is bound to a specific room and login. Local reads must not acquire credentials. */
fun interface ElectricitySource {
    suspend fun open(room: String, localOnly: Boolean): ElectricityQuery?
}

/** Data acquisition, credential renewal and guarded cache writes are owned by the host. */
interface ElectricityQuery {
    /** Capture immediately before reading rows. Concurrent writes will trigger a newer revision. */
    val revision: Long
    val preferLive: Boolean
    val meterAvailable: Boolean
    suspend fun readings(today: LocalDate): List<ElecReading>
    suspend fun updateMeter(): ElectricityUpdate
    suspend fun updateFallback(cached: Boolean): ElectricityUpdate
}

/** The host reports a result only after committing rows for the same account and room. */
sealed interface ElectricityUpdate {
    data object Saved : ElectricityUpdate
    class Failed(val message: String?) : ElectricityUpdate
}

enum class ElectricityOrigin { LOCAL, METER, FALLBACK }

class ElectricityReport(
    val revision: Long,
    val asOf: LocalDate,
    val origin: ElectricityOrigin,
    val latest: ElecReading?,
    val rows: List<ElecReading>,
    val usageByDate: Map<String, Double>,
    val yesterdayUsage: Double?,
    val estimatedDays: Double?,
    val meterError: String?,
    val fallbackError: String?,
)

interface ElectricityService {
    /** A single local meter lookup for reminders. Never loads the room history or contacts a source. */
    suspend fun latest(room: String, today: LocalDate): ElecReading?

    /** Just the previous and current day for a compact consumption widget. */
    suspend fun recent(room: String, today: LocalDate): List<ElecReading>

    /** Null means the local account could not be resolved. Zero is a valid balance. */
    suspend fun load(room: String, forceRefresh: Boolean = false, localOnly: Boolean = false): ElectricityReport?
}
