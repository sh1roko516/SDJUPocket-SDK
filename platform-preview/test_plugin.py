import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import plugin


ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples"
STUDY = EXAMPLES / "demo.study-page"
BASE = json.loads((STUDY / "manifest.json").read_text(encoding="utf-8"))


def files(**overrides):
    return {
        "manifest.json": json.dumps(BASE | overrides).encode(),
        "main.js": b"throw new Error('tool must not execute this')",
    }


class PreviewTest(unittest.TestCase):
    def test_examples_can_be_rebuilt_and_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            for source in EXAMPLES.iterdir():
                with self.subTest(example=source.name):
                    plugin_id, package = plugin.build(source)
                    self.assertEqual(source.name, plugin_id)
                    self.assertEqual(plugin.build(source), (plugin_id, package))
                    dest = Path(tmp) / f"{plugin_id}.sdplugin"
                    plugin.save(dest, package)
                    self.assertEqual(plugin.inspect_package(dest), (plugin_id, package))
                    with zipfile.ZipFile(dest) as archive:
                        self.assertEqual(archive.namelist(), ["manifest.json", "main.js"])
                        for item in archive.infolist():
                            self.assertEqual(item.compress_type, zipfile.ZIP_STORED)
                            self.assertEqual(archive.read(item), (source / item.filename).read_bytes())

    def test_limits_and_reserved_dependency(self):
        valid = files(name="🌱" * 24, version="0.9999.0",
                      dependencies={"official.study": "0.0.0"},
                      provides=["a." + "b" * 78 + "@9999"])
        valid["manifest.json"] = valid["manifest.json"].ljust(64 * 1024)
        valid["main.js"] = valid["main.js"].ljust(128 * 1024)
        self.assertEqual(plugin.validate(valid), BASE["id"])
        for key in valid:
            with self.subTest(key=key), self.assertRaises(ValueError):
                plugin.validate(valid | {key: valid[key] + b" "})

    def test_invalid_fields(self):
        bad = [
            {"format": True}, {"format": 1.0}, {"kind": "declarative"}, {"entry": "../main.js"},
            {"extra": 1}, {"id": "demo"}, {"id": "demo..study"}, {"id": "demo.1a"},
            {"id": "official.study"}, {"id": "host.study"}, {"id": "a." + "b" * 79},
            {"name": "🌱" * 25}, {"name": "\ud800"}, {"name": "ab\u202ec"}, {"name": "a\tb"},
            {"name": "a\u2028b"}, {"name": " 学习"}, {"name": "学习 "}, {"name": ""}, {"version": "01.0.0"},
            {"version": "0.0.10000"}, {"provides": ["invalid"]}, {"requires": ["demo.x@01"]},
            {"requires": ["demo.x@0"]}, {"provides": BASE["requires"]},
            {"dependencies": {BASE["id"]: "1.0.0"}}, {"dependencies": {"bad": "1.0.0"}},
            {"dependencies": {"demo.x": "1.0"}}, {"dependencies": []},
            {"dependencies": {f"demo.id{i}": "0.0.1" for i in range(17)}},
            {"permissions": ["demo.x", "demo.x"]}, {"permissions": ["demo.x@1"]},
            {"permissions": [f"demo.id{i}" for i in range(33)]}, {"permissions": [{}]},
        ]
        for change in bad:
            with self.subTest(change=change), self.assertRaises(ValueError):
                plugin.validate(files(**change))

    def test_missing_and_duplicate_keys(self):
        for key in BASE:
            incomplete = BASE.copy()
            del incomplete[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                plugin.validate(files() | {"manifest.json": json.dumps(incomplete).encode()})
        raw = files()["manifest.json"]
        for bad in [raw[:-1] + b', "\\u0069d":"demo.test"}',
                    raw.replace(b"{}", b'{"a.b":"1.0.0","a.b":"1.0.0"}')]:
            with self.assertRaisesRegex(ValueError, "重复"):
                plugin.validate(files() | {"manifest.json": bad})

    def test_invalid_utf8_and_blank(self):
        for key, data in files().items():
            for bad in [b"\xef\xbb\xbf" + data, b"\x80", b"\t \r\n"]:
                with self.subTest(key=key, data=bad), self.assertRaises(ValueError):
                    plugin.validate(files() | {key: bad})

    def test_reject_zip_variations(self):
        compressed = io.BytesIO()
        with zipfile.ZipFile(compressed, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in files().items():
                archive.writestr(name, data)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.sdplugin"
            for bad in [compressed.getvalue(), plugin.pack(files()) + b"trailing",
                        plugin.pack(files()).replace(b"main.js", b"evil.js")]:
                path.write_bytes(bad)
                with self.assertRaises(ValueError):
                    plugin.inspect_package(path)

    def test_cli_build_and_check_have_same_digest(self):
        def run(*args):
            return subprocess.check_output([sys.executable, "-B", ROOT / "plugin.py", *args])

        with tempfile.TemporaryDirectory(prefix="preview sdk ") as tmp:
            archive = Path(tmp) / f"{BASE['id']}.sdplugin"
            report = run("build", STUDY, "--out-dir", tmp)
            self.assertIn(run("check", archive), report)
            self.assertEqual(run("check", STUDY), run("check", archive))


if __name__ == "__main__":
    unittest.main()
