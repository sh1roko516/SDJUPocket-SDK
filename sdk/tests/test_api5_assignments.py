"""The host and SDK share deadline examples, with no account access or submission actions."""

import json
import unittest
from unittest.mock import patch

from sdkit.archive import project_files
from sdkit.contract import ASSIGNMENTS, Invalid, ROOT, unpack, units
from sdkit.preview import DEFAULT_TIME, FIXTURES, clock, next_assignment, preview, render

FILES = project_files(ROOT / "examples/assignment-focus")
PROJECT = unpack(FILES)
NOW = clock(DEFAULT_TIME)


def project(**changes):
    manifest = json.dumps({**PROJECT[0], **changes}).encode()
    return unpack({**FILES, "manifest.json": manifest})


class AssignmentTest(unittest.TestCase):
    def test_shared_deadline_projection(self):
        cases = json.loads((ROOT / "compat/api5/next-assignment.json").read_text(encoding="utf-8"))
        for case in cases:
            with self.subTest(case=case["name"]):
                actual = next_assignment(case["items"], clock(case["at"]))
                self.assertEqual(case["expected"], actual)

    def test_expired_cache_is_not_a_successful_empty_read(self):
        html, (state,) = preview(PROJECT, ["assignments-stale"], clock("2027-01-06T10:00:00+08:00"))
        self.assertEqual(("stale", "stale"), (state["result"], state["assignmentResult"]))
        self.assertNotIn("assignment", state)
        self.assertIn("暂无待交作业 · 上次结果，更新失败", html.decode())
        self.assertNotIn("阅读笔记", html.decode())

    def test_clock_does_not_silently_round_to_a_boundary(self):
        for digits in ("1", "01", "001", "0001", "00001", "000001"):
            _, (state,) = preview(PROJECT, ["assignments-estimated"], clock(f"2027-01-04T00:00:00.{digits}Z"))
            self.assertTrue(state["assignment"]["urgent"])
            self.assertEqual("剩余 23 小时 59 分钟", state["assignment"]["remaining"])
        for digits in ("0000001", "000000001"):
            with self.assertRaises(Invalid):
                clock(f"2027-01-04T08:00:00.{digits}+08:00")

    def test_no_parameters_and_no_implicit_grant(self):
        for low, high in [(1, 5), (4, 5), (5, 4), (9, 9)]:
            with self.subTest(low=low), self.assertRaises(Invalid) as error:
                project(api={"min": low, "max": high})
            self.assertEqual("INCOMPATIBLE", error.exception.code)
        project(api={"min": 5, "max": 999})
        for edit in ({"permissions": []}, {"requires": {}}, {"permissions": ["academic.exams.read"]},
                     {"permissions": [], "requires": {}}, {"requires": {ASSIGNMENTS: ">=0.1.0 <1.0.0"}}):
            with self.subTest(edit=edit), self.assertRaises(Invalid):
                project(**edit)
        for field in ("action", "url", "filter", "resource", "page", "text", "course"):
            view = json.loads(FILES["views/focus.json"])
            view["children"][0]["children"][0][field] = "sample"
            with self.subTest(field=field), self.assertRaises(Invalid):
                unpack({**FILES, "views/focus.json": json.dumps(view).encode()})

    def test_preview_states_and_privacy(self):
        with patch("socket.socket", side_effect=AssertionError("network")):
            html, frames = preview(PROJECT, FIXTURES[:16], NOW)
        text = html.decode()
        states = {frame["fixture"]: frame for frame in frames}
        immediate = text.split("· assignments-next</h2>")[1].split("<h2>")[0]
        self.assertNotIn("阅读笔记", immediate)
        self.assertNotIn("阅读笔记", str(states["assignments-next"]))
        self.assertNotIn("示例英语", immediate)
        self.assertIn("阅读笔记", states["assignments-estimated"]["assignment"]["title"])
        self.assertNotIn("<button", text)
        self.assertNotIn("无考试缓存", text)
        self.assertFalse(any("exam" in frame or "courseResult" in frame for frame in frames))
        for scene, result in (("assignments-empty", "empty"), ("assignments-logged-out", "logged-out"),
                              ("assignments-boundary", "empty"), ("offline", "offline"),
                              ("source-unavailable", "unavailable"), ("revoked", "denied")):
            with self.subTest(scene=scene):
                self.assertEqual(result, states[scene]["assignmentResult"])
                self.assertEqual(result, states[scene]["result"])
                self.assertNotIn("assignment", states[scene])
        for label in ("暂无待交作业", "登录学习通后查看待交作业", "暂时无法读取作业，请点刷新重试",
                      "上次结果，更新失败", "2 项待交"):
            self.assertIn(label, text)
        self.assertNotIn("<article", text.split("· revoked</h2>")[1].split("<h2>")[0])
        self.assertEqual(states["assignments-next"]["assignment"], states["assignments-stale"]["assignment"])
        self.assertEqual("stale", states["assignments-stale"]["assignmentResult"])
        for key in ("title", "course"):
            self.assertEqual(80, units(states["long-title"]["assignment"][key]))

    def test_rendering_escapes_each_field_and_highlights_only_time(self):
        _, frames = preview(PROJECT, ["assignments-next", "assignments-estimated"], NOW)
        node = {"type": "nextAssignment"}
        exact, estimated = [render(node, {}, frame) for frame in frames]
        self.assertEqual(1, exact.count('class="urgent"'))
        self.assertIn('<p class="urgent">剩余 30 分钟</p>', exact)
        for html in (exact, estimated):
            self.assertLess(html.index("项待交"), html.index("剩余"))
            self.assertLess(html.index("剩余"), html.index('class="assignment-title"'))
        self.assertNotIn('class="urgent"', estimated)
        self.assertIn("预计截止 2027-01-05 08:00", estimated)
        self.assertIn("剩余 1 天 0 小时", estimated)
        frames[0]["assignment"].update(title="<sample>", course="")
        self.assertIn("&lt;sample&gt;", render(node, {}, frames[0]))
        self.assertNotIn("<p></p>", render(node, {}, frames[0]))

    def test_card_and_page_gate_reads_but_do_not_change_grants(self):
        hidden = {"focus": {"show": "off"}}
        with patch("sdkit.preview.assignment_frame", side_effect=AssertionError("unnecessary projection")):
            _, frames = preview(PROJECT, ["offline", "revoked"], NOW,
                                {"cards": hidden, "pages": {"today": hidden}})
        self.assertEqual(["granted", "denied"], [f["authorization"] for f in frames])
        self.assertTrue(all("assignmentResult" not in f and "assignment" not in f for f in frames))
        settings = json.loads((ROOT / "fixtures/assignment-focus.json").read_text(encoding="utf-8"))
        data, _ = preview(PROJECT, ["assignments-next"], NOW, settings)
        overview, page = data.decode().split('id="frame-1-page-1"')
        self.assertIn("实验报告", overview)
        self.assertNotIn("提交前检查附件", overview)
        self.assertNotIn("实验报告", page)
        self.assertIn("提交后确认文件可正常打开", page)

    def test_all_three_capabilities_keep_distinct_results(self):
        entries = json.loads((ROOT / "compat/cases.json").read_text(encoding="utf-8"))
        case = next(row for row in entries if row["name"] == "assignment-all-three")
        mixed = unpack({name: content.encode() for name, content in case["files"].items()})
        _, frames = preview(mixed, ["assignments-logged-out", "exams-empty", "offline", "revoked"], NOW)
        self.assertEqual([("ok", "ok", "logged-out"), ("empty", "ok", "ok"), ("offline", "ok", "offline"),
                          ("denied", "denied", "denied")],
                         [(f["result"], f["courseResult"], f["assignmentResult"]) for f in frames])
        self.assertNotIn("assignment", frames[0])
        self.assertNotIn("exam", frames[1])
        self.assertIn("course", frames[2])
        self.assertFalse({"exam", "course", "assignment"}.intersection(frames[-1]))
