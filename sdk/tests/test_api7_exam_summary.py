"""API 7 keeps summary presentation separate from the original countdown permission."""

import json
import unittest
from itertools import permutations
from unittest.mock import patch

from sdkit.archive import project_files
from sdkit.contract import EXAM_SUMMARY, Invalid, ROOT, unpack
from sdkit.preview import DEFAULT_TIME, FIXTURES, clock, exam_summary_html, preview

NOW = clock(DEFAULT_TIME)
FILES = project_files(ROOT / "examples/exam-summary")
PROJECT = unpack(FILES)
MANIFEST, VIEWS, _ = PROJECT
NODE = VIEWS["views/summary.json"]


def project(node=NODE, **changes):
    return unpack({"manifest.json": json.dumps({**MANIFEST, **changes}).encode(),
                   "views/summary.json": json.dumps(node).encode()})


class ExamSummaryTest(unittest.TestCase):
    def test_closed_grammar_and_all_detail_partitions(self):
        self.assertEqual({EXAM_SUMMARY: ">=1.0.0 <2.0.0"}, MANIFEST["requires"])
        self.assertEqual([EXAM_SUMMARY + ".read"], MANIFEST["permissions"])
        for order in permutations(("type", "seat", "place", "count")):
            for breaks in range(8):
                lines = [[order[0]]]
                for i, token in enumerate(order[1:]):
                    if breaks & (1 << i):
                        lines.append([])
                    lines[-1].append(token)
                project(dict(NODE, details=lines))
        for rows in ([], ["place"], [[]], [["place"]], [["place", "seat", "count", "count"]],
                     [["place", "seat"], ["type", "place", "count"]], [["place", "seat", "count", "raw"]],
                     [["place", "seat"], ["type", "count"], []], [["place", "seat"], ["type", {}]]):
            with self.subTest(rows=rows), self.assertRaises(Invalid):
                project(dict(NODE, details=rows))
        for key in ("grade", "permissions", "action", "url", "seats", "maxItems", "count"):
            with self.subTest(field=key), self.assertRaises(Invalid):
                project(dict(NODE, **{key: "override"}))

    def test_page_and_legacy_action_grants_are_independent(self):
        for node in ({"type": "button", "text": "打开", "action": "openExams"}, {"type": "nextExam"}):
            with self.assertRaises(Invalid):
                project(node)
        old = project_files(ROOT / "examples/exam-countdown")
        with patch("sdkit.preview.exam_summary_frame", side_effect=AssertionError("summary read")):
            _, (before,) = preview(unpack(old), ["exam-summary-three"], NOW)
            self.assertNotIn("examSummaryResult", before)
        pages = [dict(id="summary", title="考试安排", cards=["summary"])]
        with patch("sdkit.preview.exam_frame", side_effect=AssertionError("legacy read")):
            html, (state,) = preview(project(pages=pages), ["exams-next"], NOW)
            self.assertNotIn("exam", state)
            self.assertEqual(1, len(state["examSummary"]["items"]))
            self.assertNotIn("seat", state["examSummary"]["items"][0])
            self.assertIn("插件页面 · 考试安排", html.decode())

    def test_legacy_and_summary_keep_separate_status_and_revocation(self):
        old = project_files(ROOT / "examples/exam-countdown")
        old_manifest = json.loads(old["manifest.json"])
        manifest = dict(MANIFEST, cards=MANIFEST["cards"] + old_manifest["cards"],
                        permissions=MANIFEST["permissions"] + old_manifest["permissions"],
                        requires={**old_manifest["requires"], **MANIFEST["requires"]})
        mixed = unpack({**FILES, **old, "manifest.json": json.dumps(manifest).encode()})
        _, (state,) = preview(mixed, ["offline"], NOW)
        self.assertEqual("offline", state["result"])
        self.assertEqual("stale", state["examSummaryResult"])
        self.assertNotIn("exam", state)
        self.assertIn("examSummary", state)
        with patch("sdkit.preview.exam_summary_frame", side_effect=AssertionError("revoked read")):
            html, (denied,) = preview(mixed, ["revoked"], NOW)
            self.assertEqual("denied", denied["examSummaryResult"])
            self.assertNotIn("examSummary", denied)
            self.assertNotIn("<article", html.decode())

    def test_display_switches_cache_and_status(self):
        scenes = [name for name in FIXTURES if name.startswith("exam-summary-")]
        scenes += ["exams-empty", "offline", "source-unavailable"]
        with patch("socket.socket", side_effect=AssertionError("network")):
            _, frames = preview(PROJECT, scenes, NOW)
        by_name = {item["fixture"]: item for item in frames}

        def render(name):
            return exam_summary_html(NODE["details"], by_name[name])

        three = by_name["exam-summary-three"]["examSummary"]
        self.assertEqual((4, 3), (three["count"], len(three["items"])))
        self.assertIn("示例教学楼 A101 · 座位号 12", render("exam-summary-three"))
        self.assertIn("示例教学楼 A101<br>座位号 12", render("exam-summary-compact"))
        self.assertIn("地点待公布", render("exam-summary-three"))
        self.assertEqual(1, render("exam-summary-three").count("共 4 场待参加"))
        self.assertIn("时间待公布", render("exam-summary-pending"))
        self.assertIn("暂无待参加的考试", render("exams-empty"))
        self.assertIn("更新中 · 缓存于", render("exam-summary-refreshing"))
        self.assertIn("更新失败", render("offline"))
        self.assertIn("正在读取教务数据", render("exam-summary-loading"))
        self.assertNotIn("examSummary", by_name["source-unavailable"])
        hidden = by_name["exam-summary-hidden"]["examSummary"]
        self.assertTrue(all(set(item) == {"title", "time"} for item in hidden["items"]))
        self.assertNotIn("<p></p>", render("exam-summary-hidden"))
        reversed_rows = exam_summary_html([["seat"], ["place"], ["count", "type"]], by_name["exam-summary-three"])
        self.assertIn("座位号 12</p><p>示例教学楼 A101", reversed_rows)

    def test_in_progress_kept_until_end_and_page_can_be_replayed(self):
        def at(time):
            _, (state,) = preview(PROJECT, ["exams-next"], clock(time))
            return state["examSummary"]
        self.assertEqual(4, at("2027-01-06T02:59:59Z")["count"])
        self.assertEqual(3, at("2027-01-06T03:00:00Z")["count"])
        self.assertEqual({"count": 0, "items": []}, at("2027-01-09T03:00:00Z"))
