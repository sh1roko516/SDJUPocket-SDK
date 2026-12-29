package com.sh1roko.sdjupocket.contracts.academic

import java.io.IOException
import kotlin.coroutines.AbstractCoroutineContextElement
import kotlin.coroutines.CoroutineContext
import kotlin.coroutines.coroutineContext

/** A locally written, user-facing message. Never attach server content, identifiers or URLs. */
class AcademicError(val notice: String) : IOException()

enum class AcademicOrigin { CACHE, SYNCED, UNSAVED }

/** Belongs to the account that opened the reader. Timestamps are epoch milliseconds. */
class AcademicSnapshot<T : Any>(
    val data: T,
    val fetchedAt: Long,
    val origin: AcademicOrigin = AcademicOrigin.CACHE,
)

/** Per-section local storage. No keys, account identifiers or database handles cross this boundary. */
interface AcademicCache<T : Any> {
    /** Bumps on an external replacement (e.g. restore). Reads of this value must not block. */
    val revision: Long get() = 0L
    suspend fun read(): AcademicSnapshot<T>?

    /**
     * Recheck the revision under the write lock. Skip superseded writes. Invoke [committed]
     * synchronously on success, before returning to a dispatcher that may have been cancelled.
     */
    suspend fun save(data: T, fetchedAt: Long, expectedRevision: Long, committed: () -> Unit)
}

class AcademicStorage(
    val exams: AcademicCache<List<ExamGroup>>,
    val grades: AcademicCache<List<GradeTerm>>,
    val plan: AcademicCache<TrainingPlan>,
)

/**
 * Request-local validity check for providers that queue work. Recheck after acquiring a
 * session and before a retry. The callback belongs to this call, never to a cached session.
 */
class AcademicReadGuard(private val checkCurrent: suspend () -> Unit) : AbstractCoroutineContextElement(Key) {
    companion object Key : CoroutineContext.Key<AcademicReadGuard> {
        suspend fun check() {
            coroutineContext[Key]?.checkCurrent?.invoke()
        }
    }
}

/** The optional host adapter owns authentication, transport and school-specific parsing. */
interface AcademicSource {
    suspend fun exams(): List<ExamGroup>
    suspend fun grades(): List<GradeTerm>
    suspend fun plan(): TrainingPlan
}

interface AcademicReader<T : Any> {
    /** Never starts a remote read or waits for a refresh. Null means no usable local snapshot. */
    suspend fun cached(): AcademicSnapshot<T>?

    /** Offline-only hosts return a local snapshot or null. Online failures propagate to the caller. */
    suspend fun refresh(): AcademicSnapshot<T>? = load {}

    /**
     * Share the cache lookup and refresh. Supply [expectedRevision] when an asynchronous
     * service lookup separates the user's action from this call. Superseded actions can
     * only read the latest local snapshot. Publish interim data in the caller's context.
     * Recheck [onlineAllowed] there before starting or taking over an online request.
     */
    suspend fun load(
        expectedRevision: Long? = null,
        onlineAllowed: suspend () -> Boolean = { true },
        onCached: (AcademicSnapshot<T>) -> Unit,
    ): AcademicSnapshot<T>?
}

interface AcademicService {
    val exams: AcademicReader<List<ExamGroup>>
    val grades: AcademicReader<List<GradeTerm>>
    val plan: AcademicReader<TrainingPlan>
}
