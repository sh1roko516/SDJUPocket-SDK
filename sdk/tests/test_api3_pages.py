"""API 3 reuses card permissions. Only generated, local preview anchors are clickable."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sdkit.archive import project_files
from sdkit.cli import create_project
from sdkit.contract import Invalid, ROOT, unpack
from sdkit.preview import DEFAULT_TIME, clock, preview

FILES = project_files(ROOT / "examples/campus-agenda")
MANIFEST = json.loads(FILES["manifest.json"])


def project(**changes):
    manifest = json.dumps({**MANIFEST, **changes}).encode()
    return unpack({**FILES, "manifest.json": manifest})


class Api3PageTest(unittest.TestCase):
    def test_no_implicit_version_or_grant(self):
        for change in ({"api": {"min": 2, "max": 3}}, {"api": {"min": 3, "max": 2}},
                       {"pages": []}, {"permissions": ["academic.exams.read"]}):
            with self.subTest(change=change), self.assertRaises(Invalid):
                project(**change)
        self.assertEqual(2, len(project()[0]["permissions"]))

    def test_local_links_escape_text_and_only_point_within_their_frame(self):
        page = {**MANIFEST["pages"][0], "title": "今日 & 明日"}
        html, _ = preview(project(pages=[page]), ["offline", "revoked", "exams-empty"], clock(DEFAULT_TIME))
        text = html.decode()
        self.assertIn("今日 &amp; 明日", text)
        self.assertNotIn("<script", text)
        self.assertNotIn("https:", text)
        for index in (1, 3):
            self.assertIn(f'href="#frame-{index}-page-1"', text)
            body = text.split(f'id="frame-{index}-page-1"')[1].split("</section>")[0]
            self.assertLess(body.index("下一节课"), body.index("近期考试"))
            self.assertLess(body.index("近期考试"), body.index("出门前"))
            self.assertIn("<button disabled>", body)
        self.assertNotIn("frame-2-", text)
        self.assertNotIn("<article", text.split("· revoked</h2>")[1].split("<h2>")[0])

    def test_duplicate_page_titles_have_distinct_labels(self):
        spec = MANIFEST["pages"][0]
        pages = [spec, {**spec, "id": "later"}, {**spec, "id": "other", "title": "学习日程 · agenda"}]
        data, _ = preview(project(pages=pages), ["courses-next"], clock(DEFAULT_TIME))
        for page in pages:
            self.assertIn(f'插件页面 · {page["title"]} · {page["id"]}', data.decode())

    def test_preview_limit_counts_expanded_pages_and_utf8(self):
        scenes = ["exams-next", "offline"]
        data, _ = preview(project(), scenes, clock(DEFAULT_TIME))
        with patch("sdkit.preview.MAX_PREVIEW_BYTES", len(data)):
            self.assertEqual(data, preview(project(), scenes, clock(DEFAULT_TIME))[0])
        with patch("sdkit.preview.MAX_PREVIEW_BYTES", len(data) - 1):
            with self.assertRaises(Invalid) as caught:
                preview(project(), scenes, clock(DEFAULT_TIME))
            self.assertEqual("LIMIT", caught.exception.code)
            self.assertLess(len(preview(project(), scenes[:1], clock(DEFAULT_TIME))[0]), len(data))

    def test_create_keeps_workspace_keys_within_legacy_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / ("7" * 91)
            created = create_project(target, "campus-agenda")
            self.assertEqual(96, len(created["id"] + "/page.agenda"))
            unpack(project_files(target))

    def test_only_same_package_page_identifiers_are_accepted(self):
        for target in ("agenda/foreign", "a--b", "Agenda", "a-b-", "a.b", "u" * 49):
            with self.subTest(target=target), self.assertRaises(Invalid):
                project(pages=[{**MANIFEST["pages"][0], "id": target}])
        for title in ("", "\u202e文本", "😀" * 17):
            with self.subTest(title=title), self.assertRaises(Invalid):
                project(pages=[{**MANIFEST["pages"][0], "title": title}])
