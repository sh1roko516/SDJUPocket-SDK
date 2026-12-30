"""Run with python -B -m unittest discover -s tests -v from sdk/."""

import hashlib
import io
import json
import os
import re
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import unquote, urlsplit

from examples.gpa_fixture import ROWS, summary, view
from sdkit.archive import archive_files, bundle, file_mode, project_files
from sdkit.contract import Invalid, LIMITS, PROTOCOL, ROOT, unpack
from sdkit.generate import generate
from sdkit.preview import DEFAULT_TIME, FIXTURES, clock, countdown, frame, preview, render

EXAMPLES = ROOT / "examples"
CASES = json.loads((ROOT / "compat/cases.json").read_text(encoding="utf-8"))
PLAIN = {key: value.encode() for key, value in CASES[0]["files"].items()}


class ContractTest(unittest.TestCase):
    def test_fractional_minute_rounding_matches_the_host(self):
        start = clock("2026-01-02T09:02:00+08:00")
        self.assertEqual(countdown(start, clock("2026-01-02T01:00:59.900Z")), "还有 2 分钟")
        self.assertEqual(countdown(start, clock("2026-01-02T01:01:00Z")), "还有 1 分钟")

    def test_button_action_uses_the_host_label(self):
        text = render({"type": "button", "text": "<提示>"}, {}, {})
        self.assertIn("<small>&lt;提示&gt;</small><button disabled>查看考试安排</button>", text)

    def test_shared_host_cases(self):
        for case in CASES:
            with self.subTest(case=case["name"]):
                data = bundle({key: value.encode() for key, value in case["files"].items()})
                if case["valid"]:
                    unpack(archive_files(data))
                else:
                    with self.assertRaises(Invalid):
                        unpack(archive_files(data))

    def test_offline_guides_link_only_to_bundled_files(self):
        guides = list(ROOT.glob("*.md"))
        for directory in ("catalog", "compat"):
            guides.extend((ROOT / directory).rglob("*.md"))
        for guide in guides:
            for link in re.findall(r"\]\(([^)]+)\)", guide.read_text(encoding="utf-8")):
                url = urlsplit(link)
                if url.scheme or not url.path:
                    continue
                with self.subTest(guide=guide.name, link=link):
                    target = (guide.parent / unquote(url.path)).resolve()
                    self.assertTrue(target.is_relative_to(ROOT) and target.exists())

    def test_generated_files_match_schema(self):
        generate(check=True)

    def test_unsigned_decimal_only_and_no_coercion(self):
        for number in ("-0", "01", "1.0", "1e1", "true", "false", "null", "NaN", "2147483648", '"2"'):
            with self.subTest(number=number), self.assertRaises(Invalid):
                invalid = '{"type":"progress","text":"x","percent":' + number + "}"
                unpack({**PLAIN, "views/main.json": invalid.encode()})

    def test_text_and_json_bounds(self):
        ok = {"type": "text", "text": "😀" * 256}
        unpack({**PLAIN, "views/main.json": json.dumps(ok).encode()})
        for text in ["", " ", "a\nb", "\x7f", "\u200f", "\u2029", "<b>", "\ud800", "😀" * 257]:
            with self.subTest(text=repr(text)), self.assertRaises(Invalid):
                unpack({**PLAIN, "views/main.json": json.dumps({"type": "text", "text": text}).encode()})
        for bad in [b"\xff", b"[" * 8000, b'{"type":"text","text":"x"}{}',
                    b'{"type":"text","text":"a","\\u0074ext":"b"}', b"\xef\xbb\xbf{}"]:
            with self.assertRaises(Invalid):
                unpack({**PLAIN, "views/main.json": bad})

    def test_view_depth_and_node_limits(self):
        def parse(node):
            unpack({**PLAIN, "views/main.json": json.dumps(node).encode()})

        def group(items):
            return {"type": "group", "children": items}

        leaf = {"type": "status", "text": "ok"}
        nested = leaf
        for _ in range(15):
            nested = group([nested])
        parse(nested)
        with self.assertRaises(Invalid):
            parse(group([nested]))
        parse(group([group([leaf] * 16)] * 3 + [group([leaf] * 11)]))
        with self.assertRaises(Invalid):
            parse(group([group([leaf] * 16)] * 3 + [group([leaf] * 12)]))

    def test_ranges_and_permissions(self):
        files = project_files(EXAMPLES / "exam-countdown")
        original = files["manifest.json"]
        for invalid in [b"1.*", b">=1.0.0", b">=1.0.0 <=2.0.0", b">=1.0.1 <2.0.0",
                        b">=01.0.0 <2.0.0", b">=0.1.0 <2147483648.0.0", b">=1.0.0 <1.0.0"]:
            with self.subTest(value=invalid), self.assertRaises(Invalid):
                unpack({**files, "manifest.json": original.replace(b">=1.0.0 <2.0.0", invalid)})
        for replacement in [b"openUrl", b"install", b"openSettings"]:
            with self.assertRaises(Invalid):
                unpack({**files, "views/next.json": files["views/next.json"].replace(b"openExams", replacement)})

    def test_weighted_static_gpa_matches_projection(self):
        example = unpack(project_files(EXAMPLES / "gpa-summary"))
        self.assertEqual([], example[0]["permissions"])
        self.assertEqual(view(), example[1]["views/main.json"])
        self.assertEqual(("GPA 3.70", "计入 2 门 · 5 学分"), summary(ROWS))
        self.assertEqual(("GPA —", "暂无可计入的课程"), summary(ROWS[2:]))
        self.assertEqual("GPA 1.01", summary([(True, "1", "1.005")])[0])
        self.assertEqual("GPA 0.00", summary([(True, "1", "0")])[0])


class ArchiveTest(unittest.TestCase):
    def test_stable_order_and_metadata(self):
        left = bundle(PLAIN)
        self.assertEqual(left, bundle(dict(reversed(list(PLAIN.items())))))
        with zipfile.ZipFile(io.BytesIO(left)) as archive:
            self.assertEqual(sorted(PLAIN), archive.namelist())
            for entry in archive.infolist():
                self.assertEqual((1980, 1, 1, 0, 0, 0), entry.date_time)
                self.assertEqual(0o100644, entry.external_attr >> 16)
                self.assertEqual(zipfile.ZIP_STORED, entry.compress_type)
                self.assertEqual(PLAIN[entry.filename], archive.read(entry))

    def test_deflate_with_signed_descriptors_and_directory(self):
        class Streaming(io.BytesIO):
            def seek(self, *_):
                raise io.UnsupportedOperation()

        output = Streaming()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in {"views/": b"", **PLAIN}.items():
                archive.writestr(name, data)
        package = output.getvalue()
        self.assertEqual(PLAIN, archive_files(package))
        broken = package.replace(b"PK\x07\x08", b"====", 1)
        with self.assertRaises(Invalid):
            archive_files(broken)

    def test_headers_paths_and_bounds(self):
        data = bundle(PLAIN)
        central = struct.unpack_from("<I", data, len(data) - 6)[0]
        for pos, replacement in [(central + 38, 0xa1ff0000), (central + 38, 0x400), (central + 8, 1),
                                 (central + 42, 1), (central + 20, 0xffffffff), (central + 24, 0xffffffff)]:
            with self.subTest(offset=pos), self.assertRaises(Invalid):
                archive_files(data[:pos] + struct.pack("<I", replacement) + data[pos + 4:])
        for damaged in [data[:-1], data + b"0", b"\0" * (LIMITS["archiveBytes"] + 1),
                        data.replace(b"manifest.json", b"manifest.jsoX", 1),
                        data.replace(b"community.demo", b"community.test", 1),
                        data.replace(b"views/main.json", b"views\\main.json"),
                        bundle({**PLAIN, "views/copy.json": b"{}"}).replace(b"copy", b"main")]:
            with self.assertRaises(Invalid):
                archive_files(damaged)
        for name in ["../file", "resources/a.js", "/views/a.json", "views/A.json",
                     "views/../a.json", "views//a.json", "lib/x.so", "app.apk", "classes.dex"]:
            with self.assertRaises(Invalid):
                archive_files(bundle({**PLAIN, name: b""}))
        with self.assertRaises(Invalid):
            archive_files(bundle({"views/main.json": b"x" * (LIMITS["viewBytes"] + 1)}))
        with self.assertRaises(Invalid):
            archive_files(bundle({f"views/a{i}.json": b"" for i in range(257)}))

    def test_no_extra_files_and_symlinks(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            (root / "manifest.json").write_bytes(b"{}")
            with self.assertRaises(Invalid):
                unpack(project_files(root))
            extra = root / "secret.txt"
            extra.write_bytes(b"not for packaging")
            with self.assertRaises(Invalid):
                project_files(root)
            extra.unlink()
            # Windows may deny creating symlinks. Exercise both lstat representations directly.
            for mode, attrs in [(stat.S_IFLNK, 0), (stat.S_IFDIR, stat.FILE_ATTRIBUTE_REPARSE_POINT)]:
                entry = SimpleNamespace(st_mode=mode, st_file_attributes=attrs)
                with patch.object(Path, "lstat", return_value=entry), self.assertRaises(Invalid):
                    file_mode(root)


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.project = unpack(project_files(EXAMPLES / "exam-countdown"))

    def test_deterministic_offline_replay(self):
        now = clock(DEFAULT_TIME)
        with patch("socket.socket", side_effect=AssertionError("network")):
            html, frames = preview(self.project, FIXTURES[:16], now)
            self.assertEqual((html, frames), preview(self.project, FIXTURES[:16], now))
        self.assertEqual(["empty", "ok", "offline", "denied", "ok", "ok", "unavailable", "ok", "ok", "ok"],
                         [item["result"] for item in frames[:10]])
        self.assertTrue(all(item["result"] == "ok" and "assignmentResult" not in item for item in frames[10:]))
        self.assertIn(b"default-src 'none'", html)
        self.assertNotIn(b"<script", html)
        for theme in ["light", "dark", "large"]:
            self.assertIn(f'class="{theme}"'.encode(), html)
        revoked = html.decode().split("· revoked</h2>")[1].split("<h2>")[0]
        self.assertIn("管理权限", revoked)
        self.assertNotIn("<article", revoked)
        self.assertNotIn("示例数学", revoked)
        self.assertNotIn("查看考试安排", revoked)
        self.assertNotIn("exam", frames[3])
        self.assertIn("新学期", frames[4]["exam"])
        self.assertEqual(80, len(frames[5]["exam"].split(" · ")[0]))
        self.assertIn("暂时无法更新考试安排", html.decode())

    def test_timezone_minute_rounding_and_expiry(self):
        def at(value):
            return frame("exams-next", clock(value), True)

        self.assertIn("还有 1 分钟", at("2027-01-06T01:29:59Z")["exam"])
        self.assertIn("还有 1 小时 0 分钟", at("2027-01-06T08:30:00+08:00")["exam"])
        self.assertIn("还有 2 天 2 小时", at(DEFAULT_TIME)["exam"])
        self.assertIn("还有 1 天 0 小时", at("2027-01-05T09:30:01+08:00")["exam"])
        self.assertIn("还有 23 小时 59 分钟", at("2027-01-05T09:31:00+08:00")["exam"])
        self.assertEqual("empty", at("2027-01-06T01:30:00Z")["result"])
        with self.assertRaises(Invalid):
            clock("2027-01-06T08:00")
        with self.assertRaises(Invalid):
            preview(self.project, FIXTURES * 3, clock(DEFAULT_TIME))


class CommandTest(unittest.TestCase):
    def run_cli(self, *args, status=0):
        result = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "sdplugin"), *args],
                                cwd=self.work, capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual(status, result.returncode, result.stderr)
        if status == 0:
            return json.loads(result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="插件 SDK ")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def test_info_reports_package_dependencies_without_a_project(self):
        info = self.run_cli("info")
        self.assertEqual(PROTOCOL["sdk"], info["sdk"])
        self.assertEqual("declarative", info["kind"])
        self.assertEqual({"min": 1, "max": 8}, info["api"])
        self.assertEqual({
            "academic.exams": {"since": 1, "version": "1.0.0", "permission": "academic.exams.read"},
            "schedule.next": {"since": 2, "version": "1.0.0", "permission": "schedule.next.read"},
            "study.assignments": {"since": 5, "version": "1.0.0", "permission": "study.assignments.read"},
            "schedule.week": {"since": 6, "version": "1.0.0", "permission": "schedule.week.read"},
            "academic.exams.summary": {"since": 7, "version": "1.0.0", "permission": "academic.exams.summary.read"},
        }, info["capabilities"])
        expected = {path.parent.name for path in EXAMPLES.glob("*/manifest.json")}
        self.assertCountEqual(expected | {"declarative"}, info["templates"])
        self.assertEqual(FIXTURES, info["fixtures"])
        self.assertEqual([], list(self.work.iterdir()))

    def test_from_empty_directory(self):
        for name in ("declarative", "hello-world", "exam-countdown", "gpa-summary", "next-course",
                     "campus-agenda", "study-focus", "quick-note", "assignment-focus", "week-schedule", "exam-summary",
                     "table-mapping"):
            with self.subTest(template=name):
                target = "exam-card" if name == "declarative" else name
                self.run_cli("create", target, "--template", name)
                checked = self.run_cli("check", target)
                demo = self.run_cli("dev", target, "--fixture", "exams-empty")
                self.assertTrue((self.work / demo["output"]).is_file())
                if name == "campus-agenda":
                    self.assertEqual({"min": 3, "max": 3}, checked["api"])
                    self.assertEqual(["agenda"], checked["pages"])
                if name == "quick-note":
                    self.assertEqual({"min": 4, "max": 4}, checked["api"])
                    self.assertEqual([], checked["permissions"])
                    self.assertEqual({}, checked["requires"])
                    self.assertEqual({"note": 1}, checked["settingsVersions"])
                if name == "table-mapping":
                    self.assertEqual({"min": 8, "max": 8}, checked["api"])
                    self.assertEqual([], checked["permissions"])
                    self.assertEqual([], checked["cards"])
                    self.assertEqual(["schedule", "exams"], [m["target"] for m in checked["tableMappings"]])
                    self.assertEqual("none", demo["frames"][0]["authorization"])
                if name == "exam-summary":
                    self.assertEqual({"min": 7, "max": 7}, checked["api"])
                    self.assertEqual(["academic.exams.summary.read"], checked["permissions"])
                    self.assertEqual({"count": 0, "items": []}, demo["frames"][0]["examSummary"])
                if name == "week-schedule":
                    self.assertEqual({"min": 6, "max": 6}, checked["api"])
                    self.assertEqual("1.0.0", checked["sdkSupport"]["schedule.week"])
                    self.assertEqual(["schedule.week.read"], checked["permissions"])
                    self.assertEqual(["current"], checked["pages"])
                    self.assertEqual(7, len(demo["frames"][0]["week"]))
                if name == "assignment-focus":
                    self.assertEqual({"min": 5, "max": 5}, checked["api"])
                    self.assertEqual("1.0.0", checked["sdkSupport"]["study.assignments"])
                    self.assertEqual(["study.assignments.read"], checked["permissions"])
                    self.assertEqual(["today"], checked["pages"])
                    self.assertEqual({"focus": 1}, checked["settingsVersions"])
                    self.assertEqual(2, demo["frames"][0]["assignment"]["count"])
                if name == "next-course":
                    self.assertEqual({"min": 2, "max": 2}, checked["api"])
                    self.assertEqual("1.0.0", checked["sdkSupport"]["schedule.next"])
                    self.assertEqual(["schedule.next.read"], checked["permissions"])
                    self.assertIn("course", demo["frames"][0])
                built = self.run_cli("build", target)
                path = self.work / built["output"]
                first = path.read_bytes()
                os.utime(self.work / target / "manifest.json", (1, 1))
                self.run_cli("build", target)
                self.assertEqual(first, path.read_bytes())
                inspected = self.run_cli("inspect", path)
                self.assertEqual(checked, inspected)
                self.assertEqual(hashlib.sha256(first).hexdigest(), inspected["sha256"])
                self.assertEqual(path.name, f"{target}.sdplugin")

    def test_failures_are_actionable_without_echoing_data(self):
        error = self.run_cli("check", ".", status=1)
        self.assertIn("manifest.json $", error)
        self.run_cli("create", "my-card")
        self.run_cli("create", "my-card", status=3)
        self.run_cli("create", "s", "--template", "script", status=2)
        path = self.work / "my-card" / "views/next.json"
        path.write_text('{"type":"button","action":"sensitive-value","text":"ok"}', encoding="utf-8")
        error = self.run_cli("build", "my-card", status=1)
        self.assertIn("views/next.json $.action", error)
        self.assertIn("建议", error)
        self.assertNotIn("sensitive-value", error)
        self.assertFalse((self.work / "dist").exists())
        path.write_text('{\n "type":\n }', encoding="utf-8")
        self.assertIn("第 3 行", self.run_cli("check", "my-card", status=1))


if __name__ == "__main__":
    unittest.main()
