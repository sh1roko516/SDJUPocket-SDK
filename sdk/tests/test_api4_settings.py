"""Card and page settings are host-rendered projections, never code or extra grants."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from sdkit.archive import project_files
from sdkit.cli import create_project, execute, parser
from sdkit.contract import Invalid, ROOT, unpack
from sdkit.preview import DEFAULT_TIME, clock, preview

FILES = project_files(ROOT / "examples/study-focus")
PROJECT = unpack(FILES)
NOW = clock(DEFAULT_TIME)


def changed(mutate):
    source = json.loads(FILES["manifest.json"])
    mutate(source["cards"][0]["settings"]["fields"])
    return unpack({**FILES, "manifest.json": json.dumps(source).encode()})


class Api4SettingsTest(unittest.TestCase):
    def test_page_and_overview_differ_without_mutating_project_or_echoing_input(self):
        source = deepcopy(PROJECT)
        sample = json.loads((ROOT / "fixtures/study-focus.json").read_text(encoding="utf-8"))
        html, frames = preview(PROJECT, ["courses-next", "revoked"], NOW, sample)
        overview, page = html.decode().split('id="frame-1-page-1"')
        self.assertNotIn("示例数学", overview)
        self.assertIn("带好实验记录本", overview)
        self.assertNotIn("复习第三章", overview)
        self.assertLess(page.index("示例数学"), page.index("示例物理"))
        self.assertNotIn("带好实验记录本", page)
        self.assertIn("复习第三章", page)
        self.assertNotIn("复习第三章", str(frames))
        self.assertNotIn("复习第三章", page.split("· revoked</h2>")[1])
        self.assertEqual(source, PROJECT)

    def test_hidden_groups_do_not_request_data_but_revocation_still_applies(self):
        values = {"focus": {"course": "off", "exam": "off", "memo": "off"}}
        html, frames = preview(PROJECT, ["offline", "revoked"], NOW, {"cards": values, "pages": {"today": values}})
        self.assertIn("内容已隐藏", html.decode())
        self.assertNotIn("courseResult", frames[0])
        self.assertNotIn("exam", frames[0])
        self.assertEqual("ok", frames[0]["result"])
        self.assertEqual("denied", frames[1]["authorization"])
        self.assertNotIn("出门前", html.decode())

    def test_invalid_overrides_never_leak_into_failures(self):
        for value in ([], {"cards": []}, {"pages": {"x": {}}}, {"pages": {"today": {"other": {}}}},
                      {"cards": {"focus": {"x": "test"}}}, {"cards": {"focus": {"first": "MUST_NOT_LOG"}}},
                      {"cards": {"focus": {"course": 1}}}, {"cards": {"focus": {"memo": "yes"}}},
                      {"cards": {"focus": {"note": "<MUST_NOT_LOG>"}}}):
            with self.subTest(value=value), self.assertRaises(Invalid) as caught:
                preview(PROJECT, ["courses-next"], NOW, value)
            self.assertNotIn("MUST_NOT_LOG", str(caught.exception))

    def test_options_defaults_and_fields_are_closed(self):
        for edit in (lambda fields: fields.extend(fields),
                     lambda fields: fields[0].update(id="unsafe/path"),
                     lambda fields: fields[0].update(type="text"),
                     lambda fields: fields[2]["options"][0].update(label=" 考试在前 "),
                     lambda fields: fields[2].update(options=[fields[2]["options"][0]]),
                     lambda fields: fields[4].update(default="x\nx"),
                     lambda fields: fields[4].update(default="📚" * 41),
                     lambda fields: fields[4].update(type="input")):
            with self.subTest(edit=edit), self.assertRaises(Invalid):
                changed(edit)

    def test_shared_view_keeps_each_cards_own_defaults(self):
        manifest = json.loads(FILES["manifest.json"])
        second = deepcopy(manifest["cards"][0])
        second["id"] = "duplicate"
        second["settings"]["fields"][4]["default"] = "第二份"
        manifest["cards"].append(second)
        source = unpack({**FILES, "manifest.json": json.dumps(manifest).encode()})
        html, _ = preview(source, ["courses-next"], NOW)
        self.assertEqual(3, html.decode().count("第二份"))
        self.assertEqual(6, html.decode().count("出门前带好校园卡。"))

    def test_cli_preview_separates_files_from_package_and_escapes_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, fixture = Path(tmp) / "sample", Path(tmp) / "values.json"
            create_project(path, "study-focus")
            build = parser().parse_args(["build", str(path), "--out-dir", tmp])
            before = execute(build)
            self.assertEqual({"focus": 1}, before["settingsVersions"])
            fixture.write_text('{"cards":{"focus":{"note":"test & memo"}}}', encoding="utf-8")
            dev = parser().parse_args(["dev", str(path), "--settings", str(fixture), "--out-dir", tmp])
            result = execute(dev)
            data = Path(result["output"]).read_bytes()
            self.assertIn(b"test &amp; memo", data)
            self.assertNotIn("test & memo", str(result))
            self.assertEqual(before, execute(build))
            for invalid in ('{"cards":{},"cards":{}}', 'null', ' ' * 65537):
                fixture.write_text(invalid, encoding="utf-8")
                with self.assertRaises(Invalid):
                    execute(dev)
                self.assertEqual(data, Path(result["output"]).read_bytes())
