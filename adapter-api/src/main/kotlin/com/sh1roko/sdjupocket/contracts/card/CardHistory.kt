package com.sh1roko.sdjupocket.contracts.card

import com.sh1roko.sdjupocket.data.model.CardTx
import java.time.DayOfWeek
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

/** Campus transaction timestamps are local to the provider, regardless of phone time zone. */
private val cardZone = ZoneId.of("Asia/Shanghai")
fun cardToday(): LocalDate = LocalDate.now(cardZone)

/** 流水的时间范围 */
enum class CardRange(val label: String) {
    ThisWeek("本周"),
    LastWeek("上周"),
    ThisMonth("本月"),
    LastMonth("上月"),
    All("全部"),
    ;

    /** 包含首尾两天的日期范围，一周从周一起算；[All] 没有范围，返回 null */
    fun resolve(today: LocalDate): DateRange? = when (this) {
        ThisWeek -> DateRange(today.with(DayOfWeek.MONDAY), today)
        LastWeek -> DateRange(today.with(DayOfWeek.MONDAY).minusWeeks(1), today.with(DayOfWeek.SUNDAY).minusWeeks(1))
        ThisMonth -> DateRange(today.withDayOfMonth(1), today)
        LastMonth -> DateRange(today.withDayOfMonth(1).minusMonths(1), today.withDayOfMonth(1).minusDays(1))
        All -> null
    }
}

data class DateRange(val start: LocalDate, val end: LocalDate) {
    /** 流水时间形如 yyyy-MM-dd HH:mm，按字符串比较即可 */
    val fromTime: String get() = start.toString() + " 00:00"
    val toTime: String get() = end.toString() + " 23:59"

    val title: String
        get() {
            val sameYear = start.year == end.year
            return start.format(if (sameYear) DAY_FORMAT else DAY_WITH_YEAR_FORMAT) + " - " +
                end.format(DAY_FORMAT)
        }
}

private val DAY_FORMAT = DateTimeFormatter.ofPattern("M/d", Locale.ROOT)
private val DAY_WITH_YEAR_FORMAT = DateTimeFormatter.ofPattern("yyyy/M/d", Locale.ROOT)

/** 消费：金额记正数；充值记负数，不算进支出 */
fun CardTx.isSpend(): Boolean = type != "充值" && amount > 0

fun CardTx.isRecharge(): Boolean = type == "充值"

/** 一批流水的合计 */
data class CardTotals(
    val spend: Double = 0.0,
    /** 充值金额合计（正数） */
    val recharge: Double = 0.0,
    val count: Int = 0,
)

fun List<CardTx>.totals(): CardTotals = CardTotals(
    spend = asSequence().filter { it.isSpend() }.sumOf { it.amount },
    recharge = asSequence().filter { it.isRecharge() }.sumOf { -it.amount },
    count = size,
)

/** 同一天的流水。列表按时间倒序，同一天的记录是连续的。 */
data class CardDay(val date: String, val rows: List<CardTx>) {
    val spend: Double get() = rows.sumOf { if (it.isSpend()) it.amount else 0.0 }
}

fun List<CardTx>.groupByDay(): List<CardDay> {
    val byDate = LinkedHashMap<String, MutableList<CardTx>>()
    for (tx in this) byDate.getOrPut(tx.time.take(10)) { ArrayList() } += tx
    return byDate.map { (date, rows) -> CardDay(date, rows) }
}

/** Preserve completed days when a transaction page splits a calendar day in two. */
fun List<CardDay>.appendTransactions(rows: List<CardTx>): List<CardDay> {
    if (rows.isEmpty()) return this
    val added = rows.groupByDay()
    val boundary = lastOrNull() ?: return added
    if (boundary.date != added.first().date) return this + added
    return buildList(size + added.size - 1) {
        addAll(this@appendTransactions.subList(0, this@appendTransactions.lastIndex))
        add(CardDay(boundary.date, boundary.rows + added.first().rows))
        addAll(added.subList(1, added.size))
    }
}
