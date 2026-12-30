"""Offline column declarations. Never accept a user document inside the plugin archive."""
import csv
import json
import unittest
from datetime import datetime
from unittest.mock import patch

from sdkit.archive import archive_files, bundle, project_files
from sdkit.contract import Invalid, ROOT, unpack
from sdkit.preview import DEFAULT_TIME, clock, preview


FILES = project_files(ROOT / "examples/table-mapping")
MANIFEST = unpack(FILES)[0]
SCHEDULE, EXAMS = MANIFEST["tableMappings"]


def project(*mappings, **changes):
    manifest = {**MANIFEST, "tableMappings": mappings, **changes}
    return unpack({"manifest.json": json.dumps(manifest).encode()})


class TableMappingsTest(unittest.TestCase):
    def test_pure_mapping_contains_no_data_or_views(self):
        self.assertEqual({"manifest.json"}, set(FILES))
        manifest, views, resources = unpack(archive_files(bundle(FILES)))
        self.assertEqual(({}, {}, [], [], {}, []), (views, resources, manifest["cards"], manifest["network"],
                                                   manifest["requires"], manifest["permissions"]))
        for item in manifest["tableMappings"]:
            path = ROOT / "fixtures" / (item["target"] + ".csv")
            with path.open(encoding="utf-8", newline="") as stream:
                reader = csv.DictReader(stream, strict=True)
                self.assertCountEqual(item["columns"].values(), reader.fieldnames)
                rows = [{key: row[header] for key, header in item["columns"].items()} for row in reader]
                self.assertEqual(2, len(rows))
                for row in rows:
                    self.assertTrue(row["name"])
                    datetime.strptime(row["date"], "%Y-%m-%d")
                    self.assertLess(datetime.strptime(row["start"], "%H:%M"), datetime.strptime(row["end"], "%H:%M"))
            with self.assertRaises(Invalid):
                unpack({**FILES, path.name: path.read_bytes()})

    def test_explicit_declarations_only(self):
        project(SCHEDULE, EXAMS, api={"min": 8, "max": 100})
        for key in ("name", "date", "start", "end"):
            columns = {k: v for k, v in EXAMS["columns"].items() if k != key}
            with self.subTest(key=key), self.assertRaises(Invalid):
                project(dict(EXAMS, columns=columns))
        for item in (1, [], {}, dict(SCHEDULE, url="https://example.test"),
                     dict(SCHEDULE, columns=dict(SCHEDULE["columns"], type="类型")),
                     dict(EXAMS, title=""), dict(EXAMS, title="禁止<b>"),
                     dict(EXAMS, columns=dict(EXAMS["columns"], seat="\u200b"))):
            with self.subTest(item=item), self.assertRaises(Invalid):
                project(item)
        with self.assertRaises(Invalid):
            project(SCHEDULE, requires={"schedule.week": ">=1.0.0 <2.0.0"}, permissions=["schedule.week.read"])

    def test_preview_escapes_text_and_never_reads_services(self):
        mapping = dict(SCHEDULE, title='课表 "A"', columns=dict(SCHEDULE["columns"], name="甲&乙"))
        with patch("sdkit.preview.exam_frame", side_effect=AssertionError("unexpected read")):
            html, frames = preview(project(mapping, EXAMS), ["exams-next", "revoked"], clock(DEFAULT_TIME))
        text = html.decode()
        self.assertIn("课表 &quot;A&quot;", text)
        self.assertIn("甲&amp;乙 → <code>name</code>", text)
        self.assertIn("座次 → <code>seat</code>", text)
        self.assertNotIn("电路分析", text)
        self.assertTrue(all(state["authorization"] == "none" for state in frames))

    def test_api8_shared_cases_match_template(self):
        corpus = json.loads((ROOT / "compat/cases.json").read_text(encoding="utf-8"))
        pair = next(c for c in corpus if c["name"] == "tables-pair")
        self.assertEqual(MANIFEST, json.loads(pair["files"]["manifest.json"]))
