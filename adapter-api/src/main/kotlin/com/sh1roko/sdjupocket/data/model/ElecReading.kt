package com.sh1roko.sdjupocket.data.model

/** A meter row uses its original reading date in storage and in encrypted backups. */
data class ElecReading(
    val roomId: String,
    val date: String,
    /** Consumption of the preceding day in kWh. Negative values mean unknown. */
    val yesterdayUsage: Double,
    /** Remaining kWh on the reading date. */
    val balance: Double?,
)

data class ElectricityPayload(
    val roomId: String,
    val readings: List<ElecReading>,
    val balance: Double,
    val snapshotDate: String,
)
