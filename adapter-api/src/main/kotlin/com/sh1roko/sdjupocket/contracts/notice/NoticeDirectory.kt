package com.sh1roko.sdjupocket.contracts.notice

import java.util.Collections

/**
 * Local rules for published addresses and opaque cursors. No session or network is needed
 * to restore an old index or open a category in the browser. Not a network permission.
 */
interface NoticeDirectory {
    /** Stable for one registered adapter. Omit unsupported sections even if their IDs are known. */
    val sections: NoticeSections get() = NoticeSections.Default

    fun categoryUrl(category: NoticeCategory): String
    fun acceptsHeadline(address: String): Boolean
    fun acceptsCursor(category: NoticeCategory, cursor: String): Boolean
    fun canOpen(address: String): Boolean
}

/** Menu order and display names may differ. Only the category IDs are durable. */
class NoticeSections(vararg rows: Pair<NoticeCategory, String>) {
    val categories: List<NoticeCategory> = Collections.unmodifiableList(rows.map { it.first })
    val labels: List<String> = Collections.unmodifiableList(rows.map { it.second.trim() })

    init {
        require(categories.isNotEmpty() && categories.distinct().size == categories.size)
        require(labels.none(String::isBlank) && labels.distinct().size == labels.size)
    }

    companion object {
        val Default = NoticeSections(*NoticeCategory.entries.map { it to it.label }.toTypedArray())
    }
}
