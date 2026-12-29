package com.sh1roko.sdjupocket.contracts.notice

/** Names are part of the existing encrypted cache keys. School endpoints belong to the source adapter. */
enum class NoticeCategory(val label: String) {
    School("校务公告"),
    Week("一周安排"),
    Campus("校内通知"),
}

/** A stable, credential-free article address and the display date supplied by the source. */
data class Headline(val title: String, val date: String, val url: String, val source: String = "") {
    // Deliberately outside the value fields. Copying or decoding a row does not grant read access.
    private var origin: Origin? = null

    /** One opaque stamp per live reader and category. A stamp never references a service or account. */
    class Origin {
        fun publish(row: Headline): Headline = row.copy().also { it.origin = this }
        fun owns(row: Headline): Boolean = row.origin === this
    }
}

/** An immutable index snapshot. The source owns the opaque next cursor. Updated is epoch milliseconds. */
data class NoticeList(
    val items: List<Headline>,
    val next: String?,
    val updated: Long = System.currentTimeMillis(),
)

/** Preserve first-page freshness and stop when pagination repeats a cursor or adds no articles. */
fun NoticeList.append(batch: NoticeList): NoticeList {
    val merged = (items + batch.items).distinctBy { it.url }
    return copy(items = merged, next = batch.next.takeIf { merged.size > items.size && it != next })
}

/**
 * Cleaned HTML with local references under https://reader.invalid/img/<number> or /link/<number>.
 * Only entries in [links] may open externally, in response to a user gesture.
 */
data class Article(
    val heading: String,
    val meta: String,
    val body: String,
    val pdf: NoticeResource? = null,
    val images: Map<String, NoticeResource> = emptyMap(),
    val links: Map<String, String> = emptyMap(),
)

enum class NoticeResourceKind { Image, Pdf }

/** A single resource bound to the originating account and request policy. No arbitrary URL input. */
fun interface NoticeResource {
    /** Main-safe, cancellable. Reject stale access, oversized files and wrong content types. */
    suspend fun read(): NoticeBytes
}

/** A bounded response and its media type. The recipient owns the byte array. */
class NoticeBytes(val bytes: ByteArray, val type: String)
