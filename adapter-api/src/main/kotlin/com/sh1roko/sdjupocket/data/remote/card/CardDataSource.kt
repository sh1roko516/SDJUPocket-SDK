package com.sh1roko.sdjupocket.data.remote.card

import com.sh1roko.sdjupocket.data.model.CardPayload
import com.sh1roko.sdjupocket.data.model.CardTx

/** Session-bound, read-only card source. It never receives a student number. */
interface CardDataSource {
    suspend fun fetch(): CardPayload

    /** Zero disables history backfill for sources without pagination. */
    val pageSize: Int get() = 0

    /** Recent first. A short page marks the end of history, so errors must throw. */
    suspend fun fetchPage(page: Int): List<CardTx> = emptyList()
}
