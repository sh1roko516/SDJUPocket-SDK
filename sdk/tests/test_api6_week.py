"""Synthetic week projection shared with the host. No private calendar or network access."""

import json
import unittest
from copy import deepcopy
from datetime import date
from unittest.mock import patch

from sdkit.archive import project_files
from sdkit.contract import Invalid, ROOT, unpack, units
from sdkit.preview import DEFAULT_TIME, clock, preview, schedule_week, week_html

FILES = project_files(ROOT / "examples/week-schedule")
PROJECT = unpack(FILES)
NOW = clock(DEFAULT_TIME)
WEEK = {"type": "scheduleWeek"}


def project(view=WEEK, **changes):
    return unpack({"manifest.json": json.dumps({**PROJECT[0], **changes}).encode(),
                   "views/week.json": json.dumps(view).encode()})


class WeekTest(unittest.TestCase):
    def test_shared_week_boundaries(self):
        cases = json.loads((ROOT / "compat/api6/schedule-week.json").read_text(encoding="utf-8"))
        for case in cases:
            with self.subTest(case=case["name"]):
                self.assertEqual(case["expected"], schedule_week(case["days"], date.fromisoformat(case["today"])))

    def test_only_valid_rows_and_safe_display_fields_count(self):
        lesson = dict(name="  示例 <课>\n   A ", place="&" * 79 + "😀", start="07:10", end="07:50", teacher="private")
        bad = [dict(lesson, start=s) for s in ("7:10", "24:01", "07:60", "07:50", "07:55")]
        bad += [dict(lesson, end="10:99"), dict(lesson, name="  \t\u200e")]
        week = schedule_week({"2027-01-04": bad + [lesson]}, NOW.date())
        self.assertEqual([dict(name="示例 <课> A", place="&" * 79, start="07:10", end="07:50")], week[0]["items"])
        self.assertEqual(0, week[0]["omitted"])
        rendered = week_html(week)
        self.assertIn("&lt;课&gt;", rendered)
        self.assertIn("&amp;", rendered)
        self.assertNotIn("private", rendered)

    def test_scope_and_minimum(self):
        self.assertEqual({"manifest.json", "views/week.json"}, set(FILES))
        self.assertEqual(("community.week", "本周课表"), (PROJECT[0]["id"], PROJECT[0]["name"]))
        project(api={"min": 6, "max": 100})
        for changes in (dict(api={"min": 5, "max": 6}), dict(api={"min": 7, "max": 7}),
                        dict(permissions=["schedule.next.read"]), dict(requires={}, permissions=[]),
                        dict(network=["https://example.org"])):
            with self.subTest(changes=changes), self.assertRaises(Invalid):
                project(**changes)
        for field in ("week", "date", "url", "place", "action", "limit", "teacher", "children"):
            with self.subTest(field=field), self.assertRaises(Invalid):
                project({**WEEK, field: "sample"})

    def test_one_node_per_card_including_inactive_branches(self):
        cards = deepcopy(PROJECT[0]["cards"])
        cards[0]["settings"] = {"version": 1, "fields": [
            {"type": "toggle", "id": "show", "label": "展示", "default": "off"}]}
        hidden = {"type": "ifSetting", "field": "show", "equals": "on", "children": [WEEK]}
        with self.assertRaises(Invalid):
            project({"type": "list", "children": [WEEK, hidden]}, cards=cards)
        with self.assertRaises(Invalid):
            project(hidden, cards=cards, requires={}, permissions=[])
        with patch("sdkit.preview.week_frame", side_effect=AssertionError("unexpected read")):
            _, (state,) = preview(project(hidden, cards=cards), ["week-current"], NOW)
            self.assertNotIn("weekResult", state)
            html, (state,) = preview(PROJECT, ["revoked"], NOW)
            self.assertEqual("denied", state["weekResult"])
            self.assertNotIn("week", state)
            self.assertNotIn("<article", html.decode())
        cards = PROJECT[0]["cards"]
        project(cards=cards + [dict(cards[0], id="second")])

    def test_per_day_availability_local_only_and_replay(self):
        scenes = ["week-current", "week-empty", "week-partial", "week-overflow", "offline", "source-unavailable",
                  "long-title"]
        with patch("socket.socket", side_effect=AssertionError("network")):
            html, (current, empty, partial, overflow, offline, missing, long) = preview(PROJECT, scenes, NOW)
        self.assertEqual("ok", current["weekResult"])
        self.assertEqual(7, len(current["week"]))
        self.assertEqual(current["week"], offline["week"])
        self.assertEqual("empty", empty["result"])
        self.assertTrue(all(day["known"] and not day["items"] for day in empty["week"]))
        self.assertEqual("partial", partial["result"])
        self.assertFalse(partial["week"][3]["known"])
        self.assertEqual(16, len(overflow["week"][0]["items"]))
        self.assertEqual(2, overflow["week"][0]["omitted"])
        self.assertEqual("unavailable", missing["weekResult"])
        self.assertNotIn("week", missing)
        for field in ("name", "place"):
            self.assertEqual(80, units(long["week"][0]["items"][0][field]))
        for message in ("无课", "暂无缓存", "另有 2 次课未显示", "暂无本周课表缓存", "周日 · 1月10日"):
            self.assertIn(message, html.decode())
        _, (later,) = preview(PROJECT, ["week-current"], clock("2027-01-10T16:00:00Z"))
        self.assertEqual("unavailable", later["weekResult"])

    def test_readers_are_independent(self):
        cases = json.loads((ROOT / "compat/cases.json").read_text(encoding="utf-8"))
        files = next(row["files"] for row in cases if row["name"] == "week-all-four")
        mixed = unpack({key: value.encode() for key, value in files.items()})
        _, (state,) = preview(mixed, ["week-partial"], NOW)
        self.assertEqual("partial", state["weekResult"])
        for key in ("exam", "course", "assignment", "week"):
            self.assertIn(key, state)
        self.assertEqual("ok", state["result"])
