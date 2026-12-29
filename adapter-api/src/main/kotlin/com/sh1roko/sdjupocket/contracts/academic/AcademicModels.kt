package com.sh1roko.sdjupocket.contracts.academic

/** Keep identifiers, grades and course details out of generated toString() methods. */
class ExamGroup(val finished: Boolean, val entries: List<Exam>, val notes: List<String>)

/** Each status owns one expandable section, even when a page or old cache has multiple tables. */
fun List<ExamGroup>.byExamStatus(): List<ExamGroup> {
    if (size <= 1 || (size == 2 && !first().finished && last().finished)) return this
    return groupBy { it.finished }.map { (finished, groups) ->
        groups.singleOrNull() ?: ExamGroup(
            finished, groups.flatMap { it.entries }, groups.flatMap { it.notes }.distinct(),
        )
    }.sortedBy { it.finished }
}

class Exam(val title: String, val type: String, val time: String, val place: String, val fields: Fields)
class GradeTerm private constructor(
    val name: String,
    val entries: List<Grade>,
    val semester: String,
    val problem: String?,
    val gpa: TermGpa,
) {
    constructor(name: String, entries: List<Grade>, semester: String, problem: String? = null) :
        this(name, entries, semester, problem, TermGpa(entries))

    fun keepingPrevious(previous: GradeTerm?): GradeTerm {
        if (problem == null || previous == null || previous.semester != semester || previous.entries.isEmpty()) return this
        return GradeTerm(previous.name, previous.entries, semester, "本学期刷新失败，保留上次读取的成绩", previous.gpa)
    }
}
class Grade(
    val title: String,
    val score: String,
    val passed: Boolean?,
    val credits: String,
    val points: String,
    val fields: Fields,
)
typealias Fields = Map<String, String>

class TrainingPlan(val title: String, val totals: Credits, val modules: List<PlanModule>)
class Credits(
    val required: String,
    val passed: String,
    val failed: String,
    val taking: String,
    val details: Fields,
) {
    val fraction = required.toFloatOrNull()?.takeIf { it.isFinite() && it > 0f }?.let { total ->
        passed.toFloatOrNull()?.takeIf { it.isFinite() }?.let { (it / total).coerceIn(0f, 1f) }
    }
}

class PlanModule(
    val title: String,
    val status: String,
    val credits: Credits,
    val courses: List<PlanCourse>,
    val children: List<PlanModule>,
)

class PlanCourse(
    val title: String,
    val code: String,
    val status: String,
    val credits: String,
    val kind: String,
    val terms: String,
    val details: Fields,
)
