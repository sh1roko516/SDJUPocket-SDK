package com.sh1roko.sdjupocket.contracts.academic

import java.math.BigDecimal
import java.math.RoundingMode

// 上海电机学院《学生手册》2024 版，学籍管理条例第十三条表 1。
private class Band(val minimum: Int, val letter: String, val points: String)

private val bands = listOf(
    Band(96, "A+", "4.5"), Band(91, "A", "4.2"), Band(86, "A-", "3.9"),
    Band(81, "B+", "3.4"), Band(76, "B", "3.1"), Band(71, "B-", "2.8"),
    Band(68, "C+", "2.3"), Band(66, "C", "2.0"), Band(63, "C-", "1.5"),
    Band(60, "D", "1.0"), Band(0, "F", "0.0"),
)
private val decimal = Regex("""[0-9]{1,3}(?:[.][0-9]{1,8})?""")
private val missing = setOf("", "-", "--", "—", "暂无", "未公布", "待公布", "未录入", "缓考")

private fun String.number() = takeIf { decimal.matches(it) }?.toBigDecimal()

private fun convertScore(score: String): BigDecimal? {
    val normalized = score.uppercase().replace('−', '-').removeSuffix("分").trim()
    val mark = normalized.number()
    val band = when {
        mark == null -> bands.find { it.letter == normalized }
        mark > BigDecimal.valueOf(100) -> null
        else -> bands.first { mark.toInt() >= it.minimum }
    }
    return band?.points?.toBigDecimal()
}

private class Course(val index: Int, val credits: BigDecimal, val points: BigDecimal, val converted: Boolean)

/** A snapshot of one published term, derived identically for network, cache and restored grades. */
class TermGpa(entries: List<Grade>) {
    val average: BigDecimal?
    val credits: BigDecimal
    val count: Int
    private val counted: Map<Int, Course>

    init {
        val courses = entries.mapIndexedNotNull { index, grade ->
            val score = grade.score.trim()
            if (score in missing) return@mapIndexedNotNull null
            val weight = grade.credits.trim().number() ?: return@mapIndexedNotNull null
            if (weight.signum() <= 0) return@mapIndexedNotNull null
            val raw = grade.points.trim()
            val converted = raw in missing
            val points = if (converted) convertScore(score) else raw.number()
            if (points == null || points > MAX_POINTS) return@mapIndexedNotNull null
            Course(index, weight, points, converted)
        }
        // Same-term repeats count once. Missing codes must never merge unrelated courses.
        val best = courses.groupBy {
            entries[it.index].fields["课程代码"]?.trim()?.takeUnless { code -> code in missing }
        }.flatMap { (code, attempts) ->
            if (code == null) attempts else listOf(attempts.maxBy { it.points })
        }
        counted = best.associateBy { it.index }
        count = best.size
        credits = best.sumOf { it.credits }
        average = if (best.isEmpty()) null else best.sumOf { it.points * it.credits }
            .divide(credits, 2, RoundingMode.HALF_UP)
    }

    fun includes(index: Int) = index in counted

    fun convertedPoints(index: Int) = counted[index]?.takeIf { it.converted }?.points

    private companion object {
        val MAX_POINTS = BigDecimal("4.5")
    }
}
