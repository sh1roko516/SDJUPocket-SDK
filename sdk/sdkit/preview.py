"""Replay local synthetic states as an inert, standalone HTML document."""

import re
from datetime import date, datetime, timedelta, timezone
from html import escape
from io import BytesIO

from .contract import (DEFS, LIMITS, NODE_CAPABILITIES, PROTOCOL, TITLE_CONTROLS, Invalid,
                       label, valid_condition, validate)

ZONE = timezone(timedelta(hours=8))
DEFAULT_TIME = "2027-01-04T08:00:00+08:00"
FIXTURES = DEFS["Preview"]["properties"]["fixture"]["enum"]
MAX_PREVIEW_BYTES = 8 * 1024 * 1024
THEMES = {"light": "浅色", "dark": "深色", "large": "大字体"}
EMPTY = "暂无待参加的考试"
COURSE_EMPTY = "今天和明天暂无后续课程或缺少离线课表"
ASSIGNMENT_EMPTY = "暂无待交作业"
ASSIGNMENT_LOGIN = "登录学习通后查看待交作业"
ASSIGNMENT_ERROR = "暂时无法读取作业，请点刷新重试"
ASSIGNMENT_STALE = "上次结果，更新失败"


def clock(value):
    try:
        # Python 3.11+ silently drops sub-microseconds, which can reverse an exact
        # deadline or urgency comparison. Older versions require 3 or 6 digits.
        if re.search(r"[.,][0-9]{7}", value):
            raise ValueError
        value = re.sub(r"[.,]([0-9]{1,6})(?=[Z+-]|$)", lambda m: "." + m[1].ljust(6, "0"), value)
        parsed = datetime.fromisoformat(value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else ""))
        if parsed.tzinfo is None:
            raise ValueError
        return parsed.astimezone(ZONE)
    except (ValueError, OverflowError):
        raise Invalid("dev", "--at", "请使用带时区的 ISO 8601 时间，秒的小数部分最多 6 位") from None


def countdown(start, now):
    minutes = max(1, 1 + (start - now - timedelta(microseconds=1)) // timedelta(minutes=1))
    if minutes >= 1440:
        days, hrs = divmod((minutes + 59) // 60, 24)
        return f"还有 {days} 天 {hrs} 小时"
    hours, mins = divmod(minutes, 60)
    if hours:
        return f"还有 {hours} 小时 {mins} 分钟"
    return f"还有 {minutes} 分钟"


def exam_title(name):
    # Keep the host's 80 UTF-16 unit bound without emitting half a surrogate pair.
    return name.encode("utf-16-le")[:160].decode("utf-16-le", errors="ignore")


def course_title(name):
    cleaned = TITLE_CONTROLS.sub(" ", name)
    return exam_title(" ".join(cleaned.split())).rstrip()


def next_course(fixture, now):
    if fixture in ("courses-empty", "source-unavailable"):
        return None
    title = "示例物理" if fixture != "long-title" else "工程应用基础与综合实践" * 10
    lessons = [(clock("2027-01-04T08:10:00+08:00"), title),
               (clock("2027-01-05T10:00:00+08:00"), "示例英语")]
    if fixture == "courses-tomorrow":
        lessons = lessons[1:]
    for start, name in lessons:
        if start > now and (start.date() - now.date()).days in (0, 1):
            return f"{course_title(name)} · {start.month}月{start.day}日 {start:%H:%M}"
    return None


def next_assignment(items, now):
    """Project just one item from synthetic pending work. The first deadline wins ties."""
    first, deadline, count = None, None, 0
    for item in items:
        due = clock(item["deadline"])
        if due <= now:
            continue
        count += 1
        if first is None or due < deadline:
            first, deadline = item, due
    if first is None:
        return None
    left = deadline - now
    minutes = left // timedelta(minutes=1)
    hours, mins = divmod(minutes, 60)
    if hours >= 24:
        remaining = f"剩余 {hours // 24} 天 {hours % 24} 小时"
    elif hours:
        remaining = f"剩余 {hours} 小时 {mins} 分钟"
    elif minutes:
        remaining = f"剩余 {minutes} 分钟"
    else:
        remaining = "不足 1 分钟"
    prefix = "预计截止" if first["approximate"] else "截止"
    return {"title": course_title(first["title"]) or "未命名作业", "course": course_title(first["course"]),
            "deadline": f"{prefix} {deadline:%Y-%m-%d %H:%M}", "remaining": remaining,
            "urgent": left < timedelta(days=1), "count": count}


def assignment_frame(fixture, now):
    if fixture == "assignments-logged-out":
        return "logged-out", None
    if fixture in ("offline", "source-unavailable"):
        return ("offline" if fixture == "offline" else "unavailable"), None
    if fixture == "assignments-empty":
        return "empty", None
    items = [
        {"title": "实验报告", "course": "示例物理", "deadline": "2027-01-04T08:30:00+08:00", "approximate": False},
        {"title": "阅读笔记", "course": "示例英语", "deadline": "2027-01-06T10:00:00+08:00", "approximate": False},
    ]
    if fixture == "assignments-boundary":
        items = [dict(items[0], deadline=DEFAULT_TIME)]
    elif fixture == "assignments-estimated":
        items = [dict(items[1], deadline="2027-01-05T08:00:00+08:00", approximate=True)]
    elif fixture == "long-title":
        items[0].update(title="综合实验报告" * 15, course="工程应用基础与综合实践" * 10)
    projected = next_assignment(items, now)
    if fixture == "assignments-stale":
        return "stale", projected
    return ("empty" if projected is None else "ok"), projected


def configured_views(manifest, views, overrides):
    """Use local synthetic values independently for each overview card and page slot."""
    def check_map(values, keys):
        if not isinstance(values, dict) or values.keys() - set(keys):
            raise Invalid("dev", "--settings", "配置文件结构或设置标识无效", "REFERENCE")

    def resolve(node, values):
        kind = node["type"]
        if kind == "settingText":
            return {"type": "text", "text": values[node["field"]]}
        if kind == "ifSetting":
            if values[node["field"]] != node["equals"]:
                return None
            kind = "group"
        if "children" not in node:
            return node
        children = [resolve(item, values) for item in node["children"]]
        shown = [item for item in children if item is not None]
        return {"type": kind, "children": shown} if shown else None

    def instance(card, raw):
        fields = {item["id"]: item for item in card.get("settings", {}).get("fields", [])}
        check_map(raw, fields)
        values = {key: item["default"] for key, item in fields.items()}
        for key, value in raw.items():
            field = fields[key]
            if not isinstance(value, str):
                raise Invalid("dev", "--settings", "配置值须为字符串")
            if field["type"] == "text":
                label(value, DEFS["TextField"]["properties"]["default"]["maxLength"], "dev", "--settings")
            elif not valid_condition(field, value):
                raise Invalid("dev", "--settings", "配置值不在开关或单选范围内")
            values[key] = value
        return resolve(views[card["view"]], values)

    cards = {c["id"]: c for c in manifest["cards"]}
    specs = manifest.get("pages", [])
    check_map(overrides, ("cards", "pages"))
    overview, pages = overrides.get("cards", {}), overrides.get("pages", {})
    check_map(overview, cards)
    check_map(pages, (p["id"] for p in specs))
    rows = {(None, key): instance(card, overview.get(key, {})) for key, card in cards.items()}
    for page in specs:
        raw = pages.get(page["id"], {})
        check_map(raw, page["cards"])
        for key in page["cards"]:
            rows[page["id"], key] = instance(cards[key], raw.get(key, {}))
    return rows


def shows(node, kind):
    return node is not None and (node["type"] == kind or any(shows(item, kind) for item in node.get("children", ())))


def exam_frame(fixture, now):
    if fixture in ("offline", "source-unavailable"):
        return ("offline" if fixture == "offline" else "unavailable"), None
    start = clock("2027-03-01T13:00:00+08:00" if fixture == "cross-term" else "2027-01-06T09:30:00+08:00")
    if fixture == "exams-empty" or start <= now:
        return "empty", None
    name = {"cross-term": "新学期模拟考试", "long-title": "跨学科综合能力与实践应用课程期末考核" * 8}.get(
        fixture, "示例数学")
    return "ok", f"{exam_title(name)} · {start.month}月{start.day}日 {start:%H:%M} · {countdown(start, now)}"


def course_frame(fixture, now):
    course = next_course(fixture, now)
    return ("ok" if course else "empty"), course


def week_dates(today):
    try:
        monday = today - timedelta(days=today.weekday())
        return [(monday + timedelta(days=i)).isoformat() for i in range(7)]
    except OverflowError:
        raise Invalid("dev", "--at", "日期超出可展示的自然周范围") from None


def schedule_week(days, today):
    """Project already merged local rows. An unknown date is different from a confirmed day off."""
    result = []
    cap = LIMITS["lessonsPerDay"]
    valid_time = DEFS["PreviewLesson"]["properties"]["start"]["pattern"]
    for key in week_dates(today):
        items = []
        for row in days.get(key, ()):
            name = course_title(row["name"])
            start, end = row["start"], row["end"]
            if name and re.fullmatch(valid_time, start) and re.fullmatch(valid_time, end) and end > start:
                items.append({"name": name, "place": course_title(row["place"]), "start": start, "end": end})
        items.sort(key=lambda item: item["start"])
        result.append({"date": key, "known": key in days, "omitted": max(0, len(items) - cap), "items": items[:cap]})
    return result


def week_frame(fixture, now):
    if fixture == "source-unavailable":
        return "unavailable", None
    # Sample data stays fixed when the replay clock moves, like other local projections.
    keys = week_dates(clock(DEFAULT_TIME).date())
    days = {key: [] for key in keys}
    if fixture != "week-empty":
        days[keys[0]] = [{"name": "示例物理", "place": "实验楼 201", "start": "08:10", "end": "09:40"}]
        days[keys[1]] = [{"name": "示例英语", "place": "教学楼 301", "start": "10:00", "end": "11:30"}]
        days[keys[6]] = [{"name": "示例实践", "place": "", "start": "14:00", "end": "15:00"}]
    if fixture == "week-partial":
        del days[keys[3]]
    elif fixture == "week-overflow":
        days[keys[0]] = [{"name": f"示例课 {h}", "place": "实验楼", "start": f"{h:02}:00",
                          "end": f"{h:02}:45"} for h in range(5, 23)]
    elif fixture == "long-title":
        days[keys[0]][0].update(name="工程应用基础与综合实践" * 10, place="示例教学中心" * 16)
    week = schedule_week(days, now.date())
    if not any(day["known"] for day in week):
        return "unavailable", None
    if not all(day["known"] for day in week):
        return "partial", week
    return ("ok" if any(day["items"] for day in week) else "empty"), week


def exam_summary_frame(fixture, now):
    """Model host-only options and cached states without exposing fields to plugin code."""
    if fixture == "source-unavailable":
        return "unavailable", None
    if fixture == "exam-summary-loading":
        return "loading", None
    expanded = fixture in ("exam-summary-three", "exam-summary-compact", "exam-summary-hidden")
    hidden = fixture == "exam-summary-hidden"
    data = [
        ("模拟高等数学", "2027-01-06", "示例教学楼 A101", "12", "期末考试"),
        ("模拟大学物理", "2027-01-07", "示例教学楼 A102", "", "期末考试"),
        ("模拟程序设计", "2027-01-08", "", "05", ""),
        ("模拟英语", "2027-01-09", "示例教学楼 B203", "08", "笔试"),
    ]
    if fixture == "long-title":
        data[0] = ("跨学科综合能力与实践课程" * 8, *data[0][1:])
    if fixture == "cross-term":
        data = [("新学期模拟考试", "2027-03-01", "", "", "")]
    if fixture == "exam-summary-pending":
        data = [("待定场次", "", "", "", "")]
    if fixture == "exams-empty":
        data = []

    pending = []
    for title, day, place, seat, kind in data:
        # In progress still counts. An unpublished time stays visible.
        start, end = ("13:00", "15:00") if fixture == "cross-term" else ("09:30", "11:00")
        if day and now >= clock(f"{day}T{end}:00+08:00"):
            continue
        item = dict(title=title, time=f"{day} {start}–{end}" if day else "时间待公布")
        if not hidden:
            item["place"] = place or "地点待公布"
            if kind:
                item["type"] = kind
            if seat and expanded:
                item["seat"] = seat
        pending.append(item)
    result = {"offline": "stale", "exam-summary-refreshing": "refreshing"}.get(
        fixture, "ok" if pending else "empty")
    return result, dict(count=len(pending), items=pending[:3 if expanded else 1])


def exam_summary_html(details, state):
    result = state["examSummaryResult"]
    if result == "denied":
        return ""
    if result == "loading":
        return "<p>正在读取教务数据</p>"
    if result == "unavailable":
        return "<p>暂时无法读取考试安排，请稍后重试</p>"

    data = state["examSummary"]
    sep = "<br>" if state["fixture"] == "exam-summary-compact" else " · "
    rows = [] if data["items"] else [f"<p>{EMPTY}</p>"]
    for i, item in enumerate(data["items"]):
        rows.append(f'<strong>{escape(item["title"])}</strong><p class="accent">{escape(item["time"])}</p>')
        values = dict(item)
        if "seat" in item:
            values["seat"] = "座位号 " + item["seat"]
        if i == len(data["items"]) - 1:
            values["count"] = f'共 {data["count"]} 场待参加'
        for keys in details:
            row = sep.join(escape(values[k]) for k in keys if k in values)
            if row:
                rows.append(f"<p>{row}</p>")
    if result == "refreshing":
        rows.append("<p>更新中 · 缓存于 07:50</p>")
    elif result == "stale":
        rows.append("<p>更新失败 · 07:50</p>")
    rows.append("<small>点击整张卡片打开宿主考试安排（模拟器禁用）</small>")
    return "".join(rows)


def visible_readers(requires, rows):
    # Stable result priority. An action may require a grant without reading or revealing any data.
    readers = (
        ("nextExam", "exam", exam_frame),
        ("nextCourse", "course", course_frame),
        ("nextAssignment", "assignment", assignment_frame),
        ("scheduleWeek", "week", week_frame),
        ("examSummary", "examSummary", exam_summary_frame),
    )
    return [(field, project) for node, field, project in readers
            if NODE_CAPABILITIES[node] in requires and any(shows(row, node) for row in rows.values())]


def frame(fixture, now, protected, readers=None):
    if fixture not in FIXTURES:
        raise Invalid("dev", "--fixture", "未知合成场景，请见 dev --help")
    if readers is None:
        readers = [("exam", exam_frame)] if protected else []
    denied = fixture == "revoked" and protected
    state = {"fixture": fixture, "at": now.isoformat(), "result": "denied" if denied else "ok",
             "authorization": "denied" if denied else "granted" if protected else "none"}
    for index, (field, project) in enumerate(readers):
        result, value = ("denied", None) if denied else project(fixture, now)
        if index == 0:
            state["result"] = result
        if field != "exam":
            state[field + "Result"] = result
        if value is not None:
            state[field] = value
    validate(state, DEFS["Preview"], "dev")
    return state


def week_html(days):
    if days is None:
        return "<p>暂无本周课表缓存</p>"
    parts = []
    for day in days:
        local = date.fromisoformat(day["date"])
        weekday = "一二三四五六日"[local.weekday()]
        parts.append(f'<div class="week-day"><strong>周{weekday} · {local.month}月{local.day}日</strong>')
        if not day["known"]:
            parts.append("<p>暂无缓存</p>")
        elif not day["items"]:
            parts.append("<p>无课</p>")
        for item in day["items"]:
            place = f' · {escape(item["place"])}' if item["place"] else ""
            parts.append(f'<p>{item["start"]}–{item["end"]}　{escape(item["name"])}{place}</p>')
        if day["omitted"]:
            parts.append(f'<small>另有 {day["omitted"]} 次课未显示</small>')
        parts.append("</div>")
    return "".join(parts)


def render(node, resources, state, page_links=None):
    if node is None:
        return "<p>内容已隐藏，可在显示设置中开启。</p>"
    kind = node["type"]
    if kind in ("group", "list"):
        items = [render(child, resources, state, page_links) for child in node["children"]]
        if kind == "group":
            return "<div>" + "".join(items) + "</div>"
        return "<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>"
    if kind == "nextExam":
        fallback = "暂时无法更新考试安排" if state["result"] in ("offline", "unavailable") else EMPTY
        return f'<p class="accent">{escape(state.get("exam", fallback))}</p>'
    if kind == "nextCourse":
        return f'<p class="accent">{escape(state.get("course", COURSE_EMPTY))}</p>'
    if kind == "examSummary":
        return exam_summary_html(node["details"], state)
    if kind == "scheduleWeek":
        return week_html(state.get("week"))
    if kind == "nextAssignment":
        result = state["assignmentResult"]
        if "assignment" not in state:
            text = {"empty": ASSIGNMENT_EMPTY, "logged-out": ASSIGNMENT_LOGIN,
                    "stale": f"{ASSIGNMENT_EMPTY} · {ASSIGNMENT_STALE}"}.get(result, ASSIGNMENT_ERROR)
            return f"<p>{text}</p>"
        item = state["assignment"]
        course = f'<p>{escape(item["course"])}</p>' if item["course"] else ""
        emphasis = ' class="urgent"' if item["urgent"] else ""
        warning = f"<p>{ASSIGNMENT_STALE}</p>" if result == "stale" else ""
        return (f'<div class="assignment-row"><p>{item["count"]} 项待交</p>'
                f'<p{emphasis}>{escape(item["remaining"])}</p></div>'
                f'<strong class="assignment-title">{escape(item["title"])}</strong>{course}'
                f'<p>{escape(item["deadline"])}</p>{warning}')
    if kind == "openPage":
        # Generated local anchors only. An authored string never becomes a URL.
        anchor, title = page_links[node["page"]]
        return f'<a href="#{anchor}">打开插件页面 · {escape(title)}</a>'
    text = escape(node["text"] if "text" in node else resources[node["resource"]])
    if kind == "progress":
        return f'<label>{text} · {node["percent"]}%<progress value="{node["percent"]}" max="100"></progress></label>'
    if kind == "button":
        note = f"<small>{text}</small>" if text != "查看考试安排" else ""
        return f'{note}<button disabled>查看考试安排</button><small>打开宿主考试页（模拟器禁用）</small>'
    tag = {"title": "h4", "status": "strong", "text": "p"}[kind]
    return f"<{tag}>{text}</{tag}>"


STYLE = """
body{max-width:1120px;margin:2rem auto;padding:1rem;background:#f2f4f9;color:#16233b;font:16px/1.5 system-ui,sans-serif}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:1rem}
article{--accent:#274ac4;padding:1rem;border-radius:1rem;background:white;overflow-wrap:anywhere}
h3,h4,p,ul,li,label,button,strong{margin:.6em 0;display:block}
h4{font-size:1.2em}
.dark{--accent:#b5caff;background:#1c2230;color:#fff}
.large{font-size:150%}
.accent,strong{color:var(--accent)}
.assignment-row{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:.3em .6em}
.assignment-row p{margin:0}
.assignment-title{color:inherit}
.week-day+.week-day{border-top:1px solid #9ea8b5}
.week-day p{margin:.25em 0 .75em}
.urgent{color:#af2c21;background:#ffebe7;border-radius:.7em;padding:.15em .5em;font-weight:600}
.dark .urgent{color:#ffaea6;background:#472725}
button{color:inherit;font:inherit;border:1px solid;padding:.45em 1em;border-radius:2em;background:transparent}
progress{display:block;width:100%;accent-color:var(--accent)}
ul{padding:0}
li+li{border-top:1px solid #9ea8b5}
a{display:inline-block;padding:.5em 0;color:var(--accent,#235bbc)}
.page-card{padding:.7em 0}
.page-card+.page-card{border-top:1px solid #9ea8b5}
"""


def preview(project, fixtures, now, settings=None):
    manifest, views, resources = project
    if not 1 <= len(fixtures) <= 16:
        raise Invalid("dev", "--replay", "重放帧数应为 1 至 16", "LIMIT")
    name = manifest.get("name", manifest["id"])
    # Shared resources and cards can be repeated across four pages, themes and frames.
    # Charge the actual UTF-8 output as we render, before building an oversized document.
    output = BytesIO()

    def emit(fragment):
        data = fragment.encode("utf-8")
        if output.tell() + len(data) + 1 > MAX_PREVIEW_BYTES:
            raise Invalid("dev", "--replay", "离线预览超过 8 MiB，请减少帧数或页面内容", "LIMIT")
        output.write(data)
        output.write(b"\n")

    for line in (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>离线预览 · {escape(name)}</title><style>{STYLE}</style><body>",
        "<h1>插件离线预览</h1><p>合成数据 · +08:00 · 每帧独立，宿主操作禁用。字体、截断、无障碍及宿主状态以 Android 实机为准。</p>",
    ):
        emit(line)
    frames = []
    cards = {card["id"]: card for card in manifest["cards"]}
    rows = configured_views(manifest, views, {} if settings is None else settings)
    readers = visible_readers(manifest["requires"], rows)
    reads_exams = any(field == "exam" for field, _ in readers)
    for i, fixture in enumerate(fixtures, 1):
        state = frame(fixture, now, bool(manifest["requires"]), readers)
        frames.append(state)
        result = state["result"]
        if len(readers) > 1:
            labels = {"exam": "考试", "course": "课程", "assignment": "作业", "week": "本周课表",
                      "examSummary": "考试摘要"}
            result = " · ".join(labels[field] + " " + state["result" if field == "exam" else field + "Result"]
                                for field, _ in readers)
        emit(f'<h2>{i} · {fixture}</h2><p>{state["at"]} · {state["authorization"]} · {result}</p>')
        if reads_exams and state["result"] in ("offline", "unavailable"):
            emit(f'<p>{PROTOCOL["errors"][state["result"]][1]}。此场景无考试缓存。</p>')
        if state["authorization"] == "denied":
            emit("<p>已撤销授权。宿主同步停用插件并隐藏卡片，前往管理权限后可重新启用。</p>")
            continue
        if "tableMappings" in manifest:
            emit("<h3>表格导入</h3><p>在手机上选择文件与映射，核对试算结果后确认。插件无法读取文件。</p>")
            emit("<section>")
            for mapping in manifest["tableMappings"]:
                label = "课表" if mapping["target"] == "schedule" else "考试"
                emit(f'<article><small>{label} · {escape(name)}</small><h4>{escape(mapping["title"])}</h4>')
                for field, header in mapping["columns"].items():
                    emit(f"<p>{escape(header)} → <code>{escape(field)}</code></p>")
                emit("</article>")
            emit("</section>")
        pages = manifest.get("pages", [])
        ambiguous = len({page["title"] for page in pages}) != len(pages)
        links = {spec["id"]: (f"frame-{i}-page-{j}",
                              f'{spec["title"]} · {spec["id"]}' if ambiguous else spec["title"])
                 for j, spec in enumerate(pages, 1)}
        if pages:
            emit(f'<h3 id="frame-{i}-cards">概览卡片</h3>')
        for key, card in cards.items():
            content = render(rows[None, key], resources, state, links)
            emit("<section>")
            for theme, title in THEMES.items():
                emit(f'<article class="{theme}"><small>{title} · 本地插件 · {escape(name)}</small>'
                              f'<h3>{escape(card.get("title", name))}</h3>{content}</article>')
            emit("</section>")
        for spec in pages:
            anchor, heading = links[spec["id"]]
            emit(f'<h3 id="{anchor}">插件页面 · {escape(heading)}</h3><section>')
            contents = "".join(
                f'<div class="page-card"><h4>{escape(cards[key].get("title", name))}</h4>'
                f'{render(rows[spec["id"], key], resources, state, links)}</div>'
                for key in spec["cards"]
            )
            for theme, title in THEMES.items():
                emit(f'<article class="{theme}"><small>{title} · 本地插件 · {escape(name)}</small>'
                              f'{contents}</article>')
            emit(f'</section><a href="#frame-{i}-cards">返回本帧卡片</a>')
    emit("</body></html>")
    return output.getvalue(), frames
