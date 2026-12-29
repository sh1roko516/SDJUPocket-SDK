package com.sh1roko.sdjupocket.data.model

import java.nio.charset.CharacterCodingException

/** Each new course_cache row must also fit the existing encrypted backup field. */
object SchedulePayload {
    const val MAX_BYTES = 1024 * 1024

    fun fits(value: String): Boolean = try {
        value.length <= MAX_BYTES && value.isNotBlank() &&
            value.encodeToByteArray(throwOnInvalidSequence = true).size <= MAX_BYTES
    } catch (_: CharacterCodingException) {
        false
    }

    fun checkSize(value: String) = require(fits(value))
}
