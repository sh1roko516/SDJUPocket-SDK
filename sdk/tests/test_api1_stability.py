"""Compatibility with SDK 0.1.0. Keep the original fixtures independent of live examples."""

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from sdkit.archive import archive_files, bundle, project_files
from sdkit.cli import execute, parser
from sdkit.contract import DEFS, PROTOCOL, ROOT, SCHEMA, Invalid, unpack
from sdkit.preview import clock, exam_title, frame, preview, render

BASE = ROOT / "compat/api1"
SCHEMA_1 = json.loads((BASE / "schema.json").read_text(encoding="utf-8"))
PACKAGES = json.loads((BASE / "packages.json").read_text(encoding="utf-8"))


def constraints(value):
    """Ignore prose and ordering of required, enum, oneOf and error sets."""
    if isinstance(value, dict):
        return {k: constraints(v) for k, v in value.items() if k != "description"}
    if isinstance(value, list):
        return sorted(map(constraints, value), key=lambda item: json.dumps(item, sort_keys=True))
    return value


class Api1StabilityTest(unittest.TestCase):
    def test_published_fields_and_view_union(self):
        self.assertEqual(SCHEMA_1["$ref"], SCHEMA["$ref"])
        # The shared editor schema is a superset. Permit only the specific additions
        # in APIs 2 through 8 and verify the actual API 1 admission rules with package fixtures.
        baseline = deepcopy(SCHEMA_1["$defs"])
        permissions = baseline["Manifest"]["properties"]["permissions"]
        permissions["items"]["enum"] = [permissions["items"].pop("const"), "schedule.next.read", "study.assignments.read",
                                         "schedule.week.read", "academic.exams.summary.read"]
        permissions["maxItems"] += 4
        baseline["Api"]["properties"]["min"]["maximum"] = 8
        # Zero cards is an API 8 exception for mapping contributions only.
        baseline["Manifest"]["properties"]["cards"]["minItems"] = 0
        baseline["Manifest"].update({
            "if": {"required": ["tableMappings"]},
            "then": {"properties": {"api": {"properties": {"min": {"minimum": 8}}}}},
            "else": {"properties": {"cards": {"minItems": 1}}},
        })
        baseline["View"]["oneOf"].append({"$ref": "#/$defs/NextCourse"})
        baseline["View"]["oneOf"].append({"$ref": "#/$defs/OpenPage"})
        baseline["View"]["oneOf"].append({"$ref": "#/$defs/IfSetting"})
        baseline["View"]["oneOf"].append({"$ref": "#/$defs/SettingText"})
        baseline["View"]["oneOf"].append({"$ref": "#/$defs/NextAssignment"})
        baseline["View"]["oneOf"].append({"$ref": "#/$defs/ScheduleWeek"})
        baseline["View"]["oneOf"].append({"$ref": "#/$defs/ExamSummary"})
        for name, expected in baseline.items():
            with self.subTest(definition=name):
                actual = dict(DEFS[name])
                if "properties" in expected:
                    # Ignore new properties, but compare all required fields and alternatives.
                    fields = actual["properties"]
                    actual["properties"] = {key: fields.get(key) for key in expected["properties"]}
                self.assertEqual(constraints(expected), constraints(actual))

    def test_capabilities_limits_and_retry_policy(self):
        expected = SCHEMA_1["x-protocol"]
        self.assertEqual(expected["api"], DEFS["Api"]["properties"]["min"]["minimum"])
        self.assertEqual(expected["kind"], PROTOCOL["kind"])
        for key, value in expected["limits"].items():
            self.assertEqual(value, PROTOCOL["limits"][key], key)
        for code, retryable in expected["retryable"].items():
            self.assertIs(retryable, PROTOCOL["errors"][code][0], code)
        for old in expected["capabilities"]:
            with self.subTest(capability=old["id"]):
                matches = [c for c in PROTOCOL["capabilities"] if c["id"] == old["id"]]
                self.assertEqual(1, len(matches))
                self.assertEqual(constraints(old), constraints({k: matches[0][k] for k in old}))

    def test_exam_ranges_and_permission_pairing(self):
        files = project_files(BASE / "examples/exam-countdown")
        manifest = json.loads(files["manifest.json"])

        def check(**changes):
            raw = json.dumps({**manifest, **changes}).encode()
            try:
                unpack({**files, "manifest.json": raw})
            except Invalid as error:
                return error.code
            return "ok"

        for bounds, code in SCHEMA_1["x-compatibility"]["examRanges"].items():
            self.assertEqual(code, check(requires={"academic.exams": bounds}), bounds)
        self.assertEqual("ok", check(api={"min": 1, "max": 2}))
        self.assertEqual("ok", check(api={"min": 2, "max": 2}))
        self.assertEqual("ok", check(api={"min": 3, "max": 3}))
        self.assertEqual("ok", check(api={"min": 4, "max": 4}))
        self.assertEqual("ok", check(api={"min": 5, "max": 5}))
        self.assertEqual("ok", check(api={"min": 6, "max": 6}))
        self.assertEqual("ok", check(api={"min": 7, "max": 7}))
        self.assertEqual("ok", check(api={"min": 8, "max": 8}))
        self.assertEqual("INCOMPATIBLE", check(api={"min": 9, "max": 9}))
        self.assertEqual("DEPENDENCY", check(permissions=[]))
        self.assertEqual("DEPENDENCY", check(requires={}))
        self.assertEqual("DEPENDENCY", check(requires={}, permissions=[]))

    def test_utf16_lengths_and_archive_bytes(self):
        files = project_files(BASE / "examples/hello-world")
        manifest = json.loads(files["manifest.json"])
        name = "😀" * (SCHEMA_1["$defs"]["Manifest"]["properties"]["name"]["maxLength"] // 2)
        for suffix in ("", "x"):
            files["manifest.json"] = json.dumps({**manifest, "name": name + suffix}).encode()
            if suffix:
                with self.assertRaises(Invalid):
                    unpack(files)
            else:
                unpack(files)
        for path, key in (("manifest.json", "manifestBytes"), ("views/main.json", "viewBytes"),
                          ("resources/hello.txt", "resourceBytes")):
            with self.subTest(path=path):
                full = "😀".encode() * (SCHEMA_1["x-protocol"]["limits"][key] // 4)
                self.assertEqual(full, archive_files(bundle({path: full}))[path])
                with self.assertRaises(Invalid) as result:
                    archive_files(bundle({path: full + b"x"}))
                self.assertEqual("LIMIT", result.exception.code)

    def test_progress_and_shanghai_countdown_units(self):
        self.assertIn("37%", render({"type": "progress", "text": "测试", "percent": 37}, {}, {}))
        for at, display in SCHEMA_1["x-compatibility"]["nextExam"].items():
            with self.subTest(at=at):
                state = frame("exams-next", clock(at), True)
                if display is None:
                    self.assertEqual("empty", state["result"])
                    self.assertNotIn("exam", state)
                else:
                    self.assertTrue(state["exam"].endswith(display), state["exam"])

    def test_button_needs_permission_without_requesting_an_exam(self):
        files = project_files(BASE / "examples/exam-countdown")
        files["views/next.json"] = json.dumps({
            "type": "group", "children": [{"type": "button", "text": "查看", "action": "openExams"}]
        }).encode()
        html, frames = preview(unpack(files), ["exams-next", "offline", "source-unavailable", "revoked"],
                               clock("2027-01-06T01:00:00Z"))
        self.assertEqual(["ok", "ok", "ok", "denied"], [f["result"] for f in frames])
        self.assertEqual(["granted"] * 3 + ["denied"], [f["authorization"] for f in frames])
        self.assertFalse(any("exam" in f for f in frames))
        self.assertNotIn("示例数学", html.decode())

    def test_title_caps_utf16_units_without_splitting_a_pair(self):
        for count in (78, 79, 80):
            name = "课" * count
            self.assertEqual(name + ("😀" if count == 78 else ""), exam_title(name + "😀尾"))

    def test_sdk010_archives_and_inspection(self):
        self.assertEqual({"hello-world", "exam-countdown", "gpa-summary"}, PACKAGES.keys())
        cli = parser()
        for name, fixture in PACKAGES.items():
            with self.subTest(example=name), tempfile.TemporaryDirectory() as out:
                source = BASE / "examples" / name
                self.assertEqual(fixture["files"], sorted(project_files(source)))
                built = execute(cli.parse_args(["build", str(source), "--out-dir", out]))
                raw = Path(built["output"]).read_bytes()
                expected = fixture["inspect"]
                self.assertEqual(expected["bytes"], len(raw))
                self.assertEqual(expected["sha256"], hashlib.sha256(raw).hexdigest())
                inspected = execute(cli.parse_args(["inspect", built["output"]]))
                current = execute(cli.parse_args(["check", str(ROOT / "examples" / name)]))
                for key, value in expected.items():
                    self.assertEqual(value, inspected[key], key)
                    if key not in ("version", "bytes", "sha256"):
                        self.assertEqual(value, current[key], key)
