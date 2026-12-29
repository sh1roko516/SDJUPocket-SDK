package com.sh1roko.sdjupocket.contracts.notice

import java.io.IOException

/** Only display fixed, safe failure messages. Never wrap cancellation as a source failure. */
open class NoticeError(val reason: String) : IOException()

/** Another window replaced the first page. Read the current snapshot before paging again. */
class NoticeListChanged : NoticeError("列表已更新，请重新刷新")

/** Main-safe, cancellable operations. Implementations validate the category, cursor and address. */
interface NoticeSource {
    /** Null requests the first page. Only a confirmed empty category may return an empty first page. */
    suspend fun list(category: NoticeCategory, cursor: String?): NoticeList

    /** Load sanitized content. Image and PDF downloads are deferred until explicitly requested. */
    suspend fun article(item: Headline): Article
}

/** Public categories continue working when campus authentication is unavailable. */
interface PublicNoticeSource : NoticeSource

/** Optional account-scoped source for the protected category. */
interface CampusNoticeSource : NoticeSource

/** Local index scoped to one account generation. Reads and writes must reject a revoked owner. */
interface NoticeIndexStore {
    companion object {
        /** Maximum headlines per account and category in one persisted snapshot. */
        const val MAX_ITEMS = 500
    }

    /** Return null for a cache miss. Do not start a network request. */
    suspend fun read(category: NoticeCategory): NoticeList?

    /** Replace the stored snapshot for this category. Throw on failure and propagate cancellation. */
    suspend fun write(category: NoticeCategory, list: NoticeList)
}

/** Keep readable results even when persisting the snapshot failed. */
data class NoticeRefresh(val list: NoticeList, val saved: Boolean = true)

/** Read-only, account-scoped service. Operations are main-safe and propagate cancellation. */
interface NoticeReaderService {
    /** Load only the local snapshot. A missing snapshot differs from a confirmed empty list. */
    suspend fun snapshot(category: NoticeCategory): NoticeList?

    /** Pass null to refresh the first page, or a same-category snapshot to append its next page. */
    // previous must be an exact snapshot of the current account and category. A window may
    // keep paging its unpersisted tail until a new first page or complete successor replaces it.
    suspend fun refresh(category: NoticeCategory, previous: NoticeList? = null): NoticeRefresh

    /**
     * Use the actual item published by this reader for this category, including restored items.
     * A raw, copied or foreign headline is not a valid article request, even on a shared portal.
     */
    suspend fun article(category: NoticeCategory, item: Headline): Article
}
