"""API 2 only exposes the next local class, independently of the exams binding."""

import json
import unittest
from unittest.mock import patch

from sdkit.archive import project_files
from sdkit.contract import CAPABILITIES, DEFS, PROTOCOL, ROOT, Invalid, unpack
from sdkit.preview import COURSE_EMPTY, DEFAULT_TIME, FIXTURES, clock, course_title, preview

COURSE = project_files(ROOT / "examples/next-course")
MANIFEST = json.loads(COURSE["manifest.json"])


def project(**changes):
    raw = json.dumps({**MANIFEST, **changes}).encode()
    return unpack({**COURSE, "manifest.json": raw})


class Api2CourseTest(unittest.TestCase):
    def test_schema_and_cli_agree_on_supported_capabilities(self):
        self.assertEqual(7, PROTOCOL["api"])
        self.assertEqual(PROTOCOL["api"], DEFS["Api"]["properties"]["min"]["maximum"])
        self.assertEqual({"academic.exams", "schedule.next", "study.assignments", "schedule.week", "academic.exams.summary"}, CAPABILITIES.keys())
        self.assertEqual(CAPABILITIES.keys(), DEFS["Requirements"]["properties"].keys())
        grants = DEFS["Manifest"]["properties"]["permissions"]
        self.assertEqual(len(CAPABILITIES), grants["maxItems"])
        self.assertEqual({c["permission"] for c in CAPABILITIES.values()}, set(grants["items"]["enum"]))

    def test_api_range_and_capability_version_are_independent(self):
        for low, high in ((1, 1), (1, 2), (1, 999), (2, 1), (8, 8)):
            with self.subTest(low=low, high=high), self.assertRaises(Invalid) as rejected:
                project(api={"min": low, "max": high})
            self.assertEqual("INCOMPATIBLE", rejected.exception.code)
        project(api={"min": 2, "max": 3})
        project(api={"min": 3, "max": 3})
        ranges = json.loads((ROOT / "compat/api1/schema.json").read_text("utf-8"))["x-compatibility"]["examRanges"]
        for bounds, result in ranges.items():
            with self.subTest(bounds=bounds):
                try:
                    project(requires={"schedule.next": bounds})
                except Invalid as error:
                    self.assertEqual(result, error.code)
                else:
                    self.assertEqual("ok", result)

    def test_course_does_not_grant_other_access(self):
        for grants in ([], ["schedule.next.read"] * 2, ["schedule.read"], ["academic.exams.read"]):
            with self.subTest(grants=grants), self.assertRaises(Invalid):
                project(permissions=grants)
        with self.assertRaises(Invalid):
            project(network=["https://example.org"])
        for field in ("room", "teacher", "text", "action", "start", "resource", "children"):
            with self.subTest(field=field), self.assertRaises(Invalid):
                node = {"type": "nextCourse", field: "test"}
                unpack({**COURSE, "views/next.json": json.dumps(node).encode()})

    def test_shanghai_calendar_days_and_exclusive_start(self):
        cases = json.loads((ROOT / "compat/api2/next-course.json").read_text("utf-8"))
        for at, expected in cases.items():
            with self.subTest(at=at):
                html, (state,) = preview(project(), ["courses-next"], clock(at))
                self.assertEqual(expected, state.get("course"))
                self.assertEqual("ok" if expected else "empty", state["result"])
                self.assertEqual(state["courseResult"], state["result"])
                self.assertIn(expected or COURSE_EMPTY, html.decode())

    def test_replay_has_no_exam_or_stale_course(self):
        with patch("socket.socket", side_effect=AssertionError("network")):
            html, frames = preview(project(), FIXTURES[:16], clock(DEFAULT_TIME))
        states = {state["fixture"]: state for state in frames}
        self.assertTrue(all("exam" not in state for state in frames))
        self.assertNotIn("<button", html.decode())
        self.assertEqual("示例物理 · 1月4日 08:10", states["offline"]["course"])
        self.assertEqual("示例英语 · 1月5日 10:00", states["courses-tomorrow"]["course"])
        self.assertEqual(80, len(states["long-title"]["course"].split(" · ")[0]))
        self.assertEqual("denied", states["revoked"]["authorization"])
        for key in ("revoked", "courses-empty", "source-unavailable"):
            self.assertNotIn("course", states[key])
        denied = html.decode().split("· revoked</h2>")[1].split("<h2>")[0]
        self.assertNotIn("<article", denied)
        self.assertNotIn("示例物理", denied)

    def test_course_title_is_single_line_and_surrogate_safe(self):
        self.assertEqual("甲 乙 丙 丁", course_title(" 甲\r\n乙\u2028丙\t\u200e丁 "))
        self.assertEqual("甲" * 79, course_title("甲" * 79 + " 乙"))
        for count in (78, 79, 80):
            prefix = "课" * count
            self.assertEqual(prefix + ("😀" if count == 78 else ""), course_title(prefix + "😀尾"))

    def test_mixed_cards_keep_independent_state(self):
        files = project_files(ROOT / "examples/exam-countdown")
        exam = json.loads(files["manifest.json"])
        manifest = {**MANIFEST, "requires": {**exam["requires"], **MANIFEST["requires"]},
                    "permissions": MANIFEST["permissions"] + exam["permissions"],
                    "cards": MANIFEST["cards"] + [{"id": "exam", "view": "views/exam.json"}]}
        mixed = unpack({**COURSE, "manifest.json": json.dumps(manifest).encode(),
                        "views/exam.json": files["views/next.json"]})
        html, frames = preview(mixed, ["exams-empty", "courses-empty", "offline", "revoked"], clock(DEFAULT_TIME))
        self.assertIn("考试 offline · 课程 ok", html.decode())
        self.assertEqual([("empty", "ok"), ("ok", "empty"), ("offline", "ok"), ("denied", "denied")],
                         [(f["result"], f["courseResult"]) for f in frames])
        self.assertEqual([(False, True), (True, False), (False, True), (False, False)],
                         [("exam" in f, "course" in f) for f in frames])

        # An openExams button alone must not subscribe to the exam feed.
        button = {"type": "button", "action": "openExams", "text": "查看"}
        with_button = unpack({**COURSE, "manifest.json": json.dumps(manifest).encode(),
                              "views/exam.json": json.dumps(button).encode()})
        _, (state,) = preview(with_button, ["offline"], clock(DEFAULT_TIME))
        self.assertNotIn("exam", state)
        self.assertEqual("ok", state["result"])
        self.assertIn("course", state)
