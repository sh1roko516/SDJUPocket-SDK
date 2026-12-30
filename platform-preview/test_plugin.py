import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import plugin


ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples"
CHAOXING_PAGE = EXAMPLES / "demo.chaoxing-page"
BASE = json.loads((CHAOXING_PAGE / "manifest.json").read_text(encoding="utf-8"))


def files(**overrides):
    return {
        "manifest.json": json.dumps(BASE | overrides).encode(),
        "main.js": b"throw new Error('tool must not execute this')",
    }


class PreviewTest(unittest.TestCase):
    def test_chaoxing_static_examples_share_preview_capability(self):
        source = json.loads((EXAMPLES / "demo.chaoxing-source/manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((BASE["format"], source["format"]), (1, 1))
        self.assertEqual(BASE["requires"], ["campus.chaoxing.read@1"])
        self.assertEqual(source["provides"], BASE["requires"])

    def test_examples_can_be_rebuilt_and_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            for source in EXAMPLES.iterdir():
                with self.subTest(example=source.name):
                    plugin_id, package = plugin.build(source)
                    self.assertEqual(source.name, plugin_id)
                    self.assertEqual(plugin.build(source), (plugin_id, package))
                    dest = Path(tmp) / plugin.package_name(plugin_id)
                    plugin.save(dest, package)
                    self.assertEqual(plugin.inspect_package(dest), (plugin_id, package))
                    with zipfile.ZipFile(dest) as archive:
                        self.assertEqual(archive.namelist(), ["manifest.json", "main.js"])
                        for item in archive.infolist():
                            self.assertEqual(item.compress_type, zipfile.ZIP_STORED)
                            self.assertEqual(archive.read(item), (source / item.filename).read_bytes())

    def test_limits_and_reserved_dependency(self):
        valid = files(name="🌱" * 24, version="0.9999.0",
                      dependencies={"official.chaoxing": "0.0.0"},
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
            {"extra": 1}, {"id": "demo"}, {"id": "demo..chaoxing"}, {"id": "demo.1a"},
            {"id": "official.chaoxing"}, {"id": "host.chaoxing"}, {"id": "a." + "b" * 79},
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
            report = run("build", CHAOXING_PAGE, "--out-dir", tmp)
            self.assertIn(run("check", archive), report)
            self.assertEqual(run("check", CHAOXING_PAGE), run("check", archive))

    def test_portable_package_names_preserve_plugin_id(self):
        for base in ("con", "prn", "aux", "nul", "com0", "com1", "lpt9"):
            plugin_id = f"{base}.demo"
            self.assertEqual(plugin.package_name(plugin_id), f"_{plugin_id}.sdplugin")
            self.assertFalse(plugin.identifier(f"_{plugin_id}"))
        for plugin_id in ("demo.con", "auxiliary.demo", "com10.demo", "con-test.demo"):
            self.assertEqual(plugin.package_name(plugin_id), f"{plugin_id}.sdplugin")
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in files(id="aux.demo").items():
                (Path(tmp) / name).write_bytes(data)
            subprocess.check_output([sys.executable, "-B", ROOT / "plugin.py", "build", tmp, "--out-dir", tmp])
            self.assertEqual(plugin.inspect_package(Path(tmp) / "_aux.demo.sdplugin"), plugin.build(Path(tmp)))

    def test_cli_reports_unsupported_zip_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unsupported.sdplugin"
            package = bytearray(plugin.pack(files()))
            package[package.index(b"PK\x01\x02") + 6] = 99  # Central directory version needed to extract.
            path.write_bytes(package)
            result = subprocess.run([sys.executable, "-B", ROOT / "plugin.py", "check", path],
                                    capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"ZIP", result.stderr)
            self.assertNotIn(b"Traceback", result.stderr)


PREVIEW = {"format": 2, "settings": [], "inputs": [], "samples": []}
TOGGLE = {"key": "show_done", "type": "toggle", "title": "已完成任务", "default": "false"}
CHOICE = {"key": "sort", "type": "choice", "title": "排序", "default": "课程", "options": ["课程", "时间"]}
RANGE = {"key": "count", "type": "range", "title": "数量", "default": "5", "min": 1, "max": 9, "step": 2}
TEXT = {"key": "name", "type": "text", "title": "列表标题", "default": ""}


class ContributionsTest(unittest.TestCase):
    def reject(self, **changes):
        with self.subTest(changes=changes), self.assertRaises(ValueError):
            plugin.validate(files(**(PREVIEW | changes)))

    def test_version_and_required_fields(self):
        self.assertEqual(plugin.validate(files(**PREVIEW)), BASE["id"])
        for key in ("settings", "inputs", "samples"):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    plugin.validate(files(**{key: []}))
                with self.assertRaises(ValueError):
                    plugin.validate(files(**{k: v for k, v in PREVIEW.items() if k != key}))
                self.reject(**{key: [None]})
                self.reject(**{key: {}})
        self.reject(format=2.0)
        self.reject(format=3)
        self.reject(extra=[])
        raw = files(**(PREVIEW | {"settings": [TEXT]}))
        raw["manifest.json"] = raw["manifest.json"].replace(b'"key":', b'"k\\u0065y":"x","key":')
        with self.assertRaisesRegex(ValueError, "重复"):
            plugin.validate(raw)

    def test_limits_and_types(self):
        valid = [TOGGLE, CHOICE, RANGE, TEXT, TEXT | {"key": "a" * 32, "default": "🌱" * 40},
                 CHOICE | {"key": "color", "options": ["课程"] + [str(i) for i in range(7)]}]
        valid += [TOGGLE | {"key": f"k-{i}"} for i in range(16 - len(valid))]
        self.assertEqual(plugin.validate(files(**(PREVIEW | {"settings": valid}))), BASE["id"])
        self.reject(settings=valid + [TEXT | {"key": "extra"}])
        self.reject(settings=[TOGGLE, TEXT | {"key": TOGGLE["key"]}])
        self.reject(settings=[{"key": "a", "type": "text", "title": "文本"}])
        for change in ({"key": "A"}, {"key": "_a"}, {"key": "a" * 33}, {"key": None},
                       {"title": "\u200e任务"}, {"title": "🌱" * 25}, {"title": " "},
                       {"type": []}, {"type": "html"}, {"default": True}, {"default": "0"},
                       {"default": "True"}, {"options": ["true", "false"]}):
            self.reject(settings=[TOGGLE | change])
        for value in ("🌱" * 41, " title", "a\nb", 1, "\udfff"):
            self.reject(settings=[TEXT | {"default": value}])

    def test_choice_requires_distinct_labels_and_existing_default(self):
        for options in (["课程"], ["课程", "课程"], ["课程", " "], ["课程", {}], ["时间", "名称"],
                        ["课程", "a" * 49], ["课程"] + [str(i) for i in range(8)], "课程"):
            self.reject(settings=[CHOICE | {"options": options}])
        self.reject(settings=[CHOICE | {"default": 0}])

    def test_range_no_coercion_or_off_grid_values(self):
        for change in ({"min": 0, "max": 10000, "step": 100, "default": "0"},
                       {"min": 0, "max": 100, "step": 1, "default": "100"}):
            self.assertEqual(plugin.validate(files(**(PREVIEW | {"settings": [RANGE | change]}))), BASE["id"])
        for change in ({"min": True}, {"min": -1}, {"min": 9}, {"max": 5.0}, {"max": 10001},
                       {"step": 0}, {"step": False}, {"step": 3}, {"step": "2"}, {"max": 203},
                       {"default": "8"}, {"default": "05"}, {"default": 5}, {"default": "５"},
                       {"default": "11"}, {"default": "0"}):
            self.reject(settings=[RANGE | change])
        raw = files(**(PREVIEW | {"settings": [RANGE]}))
        raw["manifest.json"] = raw["manifest.json"].replace(b'"min": 1', b'"min": -0')
        with self.assertRaisesRegex(ValueError, "负号"):
            plugin.validate(raw)

    def test_inputs_and_samples_are_distinct_subsets(self):
        for field, declared, label, limit in (("inputs", "requires", "title", 48),
                                               ("samples", "provides", "preview", 120)):
            capabilities = [f"sample.task{i}@1" for i in range(9)]
            rows = [{"capability": c, label: "🌱" * (limit // 2)} for c in capabilities]
            config = {declared: capabilities, field: rows[:8]}
            self.assertEqual(plugin.validate(files(**(PREVIEW | config))), BASE["id"])
            for bad in (rows, rows[:1] * 2, [rows[0] | {"capability": "sample.task0@2"}],
                        [rows[0] | {"capability": []}], [rows[0] | {"extra": 1}],
                        [{"capability": capabilities[0]}], [rows[0] | {label: ""}],
                        [rows[0] | {label: "a" * (limit + 1)}]):
                self.reject(**{declared: capabilities, field: bad})


COMPUTE = PREVIEW | {"format": 3, "execution": "compute@1", "provides": [], "requires": [],
                     "dependencies": {}, "permissions": []}


class ComputeTest(unittest.TestCase):
    def test_explicit_contract_and_preview_separation(self):
        # The test source throws if run. Validation is deliberately limited to data.
        self.assertEqual(plugin.validate(files(**COMPUTE)), BASE["id"])
        for old in (BASE, BASE | PREVIEW):
            with self.assertRaises(ValueError):
                plugin.validate(files(**old, execution="compute@1"))
        for invalid in ("compute@2", "compute@1 ", "Compute@1", "", 1, True, None, [], {}):
            with self.subTest(execution=invalid), self.assertRaises(ValueError):
                plugin.validate(files(**(COMPUTE | {"execution": invalid})))
        for field in ("execution", "settings", "inputs", "samples"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                plugin.validate(files(**{key: value for key, value in COMPUTE.items() if key != field}))
        raw = files(**COMPUTE)
        raw["manifest.json"] = raw["manifest.json"].replace(b'"execution":', b'"execution":"compute@1","execution":')
        with self.assertRaisesRegex(ValueError, "重复"):
            plugin.validate(raw)

    def test_raw_nul_only_rejected_in_executable_source(self):
        raw = {"main.js": b"const value = '\x00'"}
        with self.assertRaisesRegex(ValueError, r"U\+0000"):
            plugin.validate(files(**COMPUTE) | raw)
        for old in (BASE, BASE | PREVIEW):
            self.assertEqual(plugin.validate(files(**old) | raw), BASE["id"])
        escaped = {"main.js": b"const value = '\\u0000'"}
        self.assertEqual(plugin.validate(files(**COMPUTE) | escaped), BASE["id"])

    def test_only_local_settings_allowed(self):
        valid = COMPUTE | {"settings": [TOGGLE, CHOICE, RANGE, TEXT]}
        self.assertEqual(plugin.validate(files(**valid)), BASE["id"])
        for change in ({"permissions": ["chaoxing.records.read"]}, {"dependencies": {"demo.source": "1.0.0"}},
                       {"provides": ["demo.source@1"]}, {"requires": ["demo.source@1"]},
                       {"inputs": [{"capability": "demo.source@1", "title": "来源"}]},
                       {"samples": [{"capability": "demo.source@1", "preview": "内容"}]},
                       {"requires": False}, {"dependencies": []}, {"permissions": None},
                       {"settings": [RANGE | {"default": "4"}]}, {"format": 3.0}, {"format": 4}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                plugin.validate(files(**(valid | change)))


SERVICE = PREVIEW | {
    "format": 4, "execution": "service@1",
    "inputs": [{"capability": name, "title": "书目"} for name in BASE["requires"]],
    "provides": ["demo.chaoxing.page@1"],
    "samples": [{"capability": "demo.chaoxing.page@1", "preview": "学习"}],
    "permissions": ["local.events", "local.storage"],
}


class ServiceTest(unittest.TestCase):
    def test_service_permissions_and_dependencies(self):
        for perms in ([], ["local.events"], ["local.storage"], SERVICE["permissions"]):
            package = files(**(SERVICE | {"permissions": perms, "dependencies": {"demo.base": "1.2.0"}}))
            self.assertEqual(plugin.validate(package), BASE["id"])
        for example in ("demo.planner", "demo.library"):
            manifest = ROOT / "typescript" / "examples" / example / "manifest.json"
            raw = files() | {"manifest.json": manifest.read_bytes()}
            self.assertEqual(plugin.validate(raw), example)

    def test_cannot_coerce_versions_or_leave_inputs_and_samples_partial(self):
        for change in ({"execution": "service@2"}, {"execution": "compute@1"}, {"format": 3},
                       {"format": 5}, {"format": 4.0}, {"inputs": []}, {"samples": []},
                       {"requires": BASE["requires"] + ["demo.books.read@2"]},
                       {"provides": BASE["provides"] + ["demo.shelf@1"]},
                       {"permissions": ["local.storage", "network.fetch"]},
                       {"permissions": ["local.events", "local.events"]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                plugin.validate(files(**(SERVICE | change)))
        with self.assertRaisesRegex(ValueError, r"U\+0000"):
            plugin.validate(files(**SERVICE) | {"main.js": b"//\x00"})


REQUEST = {"provider": "school.sdju", "session": "sdju.jwgl.session@1", "operation": "demo.enrolments.read"}
QUERY = SERVICE | {"format": 5, "permissions": ["school.query"], "requests": [REQUEST],
                   "dependencies": {"school.sdju": "1.0.0"}}


class SessionTest(unittest.TestCase):
    def test_declared_requests(self):
        manifest = ROOT / "typescript" / "examples" / "demo.enrolments" / "manifest.json"
        self.assertEqual(plugin.validate(files() | {"manifest.json": manifest.read_bytes()}), "demo.enrolments")
        rows = [REQUEST | {"operation": f"demo.term{i}"} for i in range(8)]
        package = files(**(QUERY | {"requests": rows, "permissions": ["school.query", "local.storage", "local.events"]}))
        self.assertEqual(plugin.validate(package), BASE["id"])
        with self.assertRaises(ValueError):
            plugin.validate(files(**(QUERY | {"requests": rows + [REQUEST]})))

    def test_rejects_unknown_ambiguous_or_malformed_session_requests(self):
        other = REQUEST | {"provider": "another.adapter", "operation": "demo.other"}
        for rows in ([], [None], None, {}, [REQUEST, REQUEST], [REQUEST, other], [{"session": REQUEST["session"]}],
                     [REQUEST | {"url": "https://example.invalid"}], [REQUEST | {"provider": "missing.plugin"}],
                     [REQUEST | {"provider": {}}], [REQUEST | {"operation": "read"}],
                     [REQUEST | {"operation": "a." + "b" * 79}], [REQUEST | {"operation": "demo.Read"}],
                     [REQUEST | {"session": "demo.session@0"}], [REQUEST | {"session": []}],
                     [REQUEST | {"session": BASE["requires"][0]}], [REQUEST | {"session": SERVICE["provides"][0]}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                plugin.validate(files(**(QUERY | {"requests": rows,
                                                 "dependencies": QUERY["dependencies"] | {"another.adapter": "0.1.0"}})))

    def test_school_query_requires_explicit_new_format_and_permission(self):
        for change in ({"format": 4}, {"permissions": []}, {"execution": "compute@1"}, {"inputs": []},
                       {"permissions": ["school.query", "school.write"]}, {"permissions": ["local.events"]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                plugin.validate(files(**(QUERY | change)))
        with self.assertRaises(ValueError):
            plugin.validate(files(**(SERVICE | {"permissions": ["school.query"]})))

    def test_query_is_default_and_mode_is_strict(self):
        for manifest in (QUERY, QUERY | {"format": 6, "execution": "page@1"}):
            for row in (REQUEST, REQUEST | {"mode": "query"}):
                self.assertEqual(plugin.validate(files(**(manifest | {"requests": [row]}))), BASE["id"])
            for mode in ("", "QUERY", "write", "action ", None, True, 0, [], {}):
                with self.subTest(mode=mode, version=manifest["format"]), self.assertRaisesRegex(ValueError, "mode"):
                    plugin.validate(files(**(manifest | {"requests": [REQUEST | {"mode": mode}]})))


PAGE = SERVICE | {"format": 6, "execution": "page@1", "requests": []}


class SourceModeTest(unittest.TestCase):
    legacy = SERVICE["inputs"][0]
    single = legacy | {"mode": "single"}
    multiple = {"capability": "schedule.source@1", "title": "课表", "mode": "multiple"}

    def test_legacy_and_explicit_inputs(self):
        for base in (SERVICE, PAGE):
            self.assertEqual(plugin.validate(files(**base)), BASE["id"])
            for inputs in ([self.single], [self.multiple], [self.single, self.multiple]):
                for permissions in ([], ["local.storage"]):
                    manifest = base | {"requires": [row["capability"] for row in inputs], "inputs": inputs,
                                       "permissions": permissions}
                    with self.subTest(manifest=manifest):
                        self.assertEqual(plugin.validate(files(**manifest)), BASE["id"])

    def test_cannot_mix_legacy_and_explicit_or_change_samples(self):
        for base in (SERVICE, PAGE):
            valid = base | {"permissions": [], "inputs": [self.single]}
            mixed = {"requires": [self.single["capability"], self.multiple["capability"]]}
            for change in (mixed | {"inputs": [self.legacy, self.multiple]},
                           mixed | {"inputs": [self.multiple, self.legacy]},
                           {"samples": [base["samples"][0] | {"mode": "single"}]},
                           {"inputs": [self.single | {"provider": "demo.example"}]},
                           {"inputs": [self.single, self.single | {"mode": "multiple"}]}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    plugin.validate(files(**(valid | change)))
            for mode in ("", 1, False, None, {}, [], "SINGLE", "multiple ", "query", "action"):
                with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "mode"):
                    plugin.validate(files(**(valid | {"inputs": [self.legacy | {"mode": mode}]})))

    def test_sources_cannot_opt_into_other_permissions_or_requests(self):
        for base in (SERVICE, PAGE):
            for permission in ("local.events", "school.query", "school.action", "chaoxing.records.read"):
                with self.subTest(permission=permission), self.assertRaises(ValueError):
                    plugin.validate(files(**(base | {"inputs": [self.single], "permissions": [permission]})))
        learning = PAGE | {"requires": [plugin.CHAOXING_CAPABILITY], "provides": [], "samples": [],
                           "permissions": ["chaoxing.records.read"], "dependencies": {}}
        for base in (PREVIEW, QUERY, QUERY | {"format": 6, "execution": "page@1"}, learning):
            cap = base.get("requires", BASE["requires"])[0]
            manifest = base | {"inputs": [self.legacy | {"capability": cap}]}
            self.assertEqual(plugin.validate(files(**manifest)), BASE["id"])
            with self.subTest(version=base["format"]), self.assertRaisesRegex(ValueError, "mode"):
                plugin.validate(files(**(manifest | {"inputs": [self.single | {"capability": cap}]})))


class ActionTest(unittest.TestCase):
    action = REQUEST | {"mode": "action", "operation": "demo.selection.add"}
    page = PAGE | {
        "permissions": ["school.query", "school.action"], "dependencies": QUERY["dependencies"],
        "requests": [REQUEST, action], "requires": [], "inputs": [], "provides": [], "samples": [],
    }

    def test_actions_share_the_request_limit_and_can_precede_queries(self):
        actions = [self.action | {"operation": f"demo.action{i}"} for i in range(7)]
        rows = actions + [REQUEST | {"mode": "query"}]
        other = {"session": "demo.session@2"}
        for valid in (self.page, self.page | {"requests": rows},
                      self.page | {"requests": [REQUEST, self.action, self.action | other, REQUEST | other],
                                   "permissions": ["school.action", "school.query"]}):
            for signed in (True, False):
                self.assertEqual(plugin.validate(files(**valid), signed=signed), BASE["id"])
        with self.assertRaisesRegex(ValueError, "8"):
            plugin.validate(files(**(self.page | {"requests": rows + [self.action]})))

    def test_action_requires_separate_permission_and_query_in_each_session(self):
        for change in (
            {"permissions": ["school.query"]}, {"permissions": ["school.action"]},
            {"requests": [REQUEST]}, {"requests": [self.action], "permissions": ["school.action"]},
            {"requests": [REQUEST, self.action, self.action | {"session": "demo.other@1"}]},
            {"requests": [REQUEST, REQUEST | {"mode": "action"}]},
            {"requests": [REQUEST, self.action | {"provider": "demo.other"}],
             "dependencies": QUERY["dependencies"] | {"demo.other": "1.0.0"}},
            {"requests": [REQUEST, self.action | {"approved": True}]}, {"dependencies": {}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                plugin.validate(files(**(self.page | change)))

    def test_action_page_cannot_use_service_contract_or_other_permissions(self):
        for change in (
            {"format": 5, "execution": "service@1"},
            {"requires": BASE["requires"], "inputs": SERVICE["inputs"]},
            {"provides": SERVICE["provides"], "samples": SERVICE["samples"]},
            *({"permissions": [*self.page["permissions"], extra]}
              for extra in ("local.storage", "local.events", "chaoxing.records.read", "network.request")),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                plugin.validate(files(**(self.page | change)))


class ChaoxingTest(unittest.TestCase):
    capability = "chaoxing.records.read@1"
    provider = PAGE | {
        "permissions": ["chaoxing.account.read"], "dependencies": {}, "requires": [], "inputs": [],
        "provides": [capability], "samples": [{"capability": capability, "preview": "待交作业和考试"}],
    }
    reader = PAGE | {
        "permissions": ["chaoxing.records.read"], "dependencies": {}, "provides": [], "samples": [],
        "requires": [capability], "inputs": [{"capability": capability, "title": "学习记录"}],
    }

    def test_roles_are_exclusive_and_cover_only_the_chaoxing_service(self):
        for role in (self.reader, self.provider):
            self.assertEqual(plugin.validate(files(**role)), BASE["id"])
            self.assertEqual(plugin.validate(files(**role), signed=True), BASE["id"])
            for change in ({"permissions": []}, {"permissions": ["local.storage"]},
                           {"permissions": ["chaoxing.records.read", "chaoxing.account.read"]},
                           {"permissions": role["permissions"] + ["local.events"]},
                           {"dependencies": {"demo.other": "1.0.0"}},
                           {"requests": [REQUEST]}, {"requires": [], "provides": [], "samples": [], "inputs": []},
                           {"permissions": (self.provider if role == self.reader else self.reader)["permissions"]},
                           {"requires": role["requires"] + BASE["requires"], "inputs": role["inputs"] + SERVICE["inputs"]},
                           {"provides": role["provides"] + SERVICE["provides"], "samples": role["samples"] + SERVICE["samples"]},
                           {"inputs": []} if role == self.reader else {"samples": []}):
                with self.subTest(role=role["permissions"], change=change), self.assertRaises(ValueError):
                    plugin.validate(files(**(role | change)))

    def test_chaoxing_capability_and_permissions_are_reserved_for_executable_pages(self):
        for old in (BASE, BASE | PREVIEW):
            self.assertEqual(plugin.validate(files(**(old | {"permissions": ["chaoxing.records.read"]}))), BASE["id"])
        for old in (COMPUTE, SERVICE, QUERY):
            for changes in ({"permissions": ["chaoxing.account.read"]}, {"permissions": ["chaoxing.records.read"]},
                            {"provides": [self.capability]}, {"requires": [self.capability]}):
                with self.subTest(version=old["format"], changes=changes), self.assertRaisesRegex(ValueError, "学习记录"):
                    plugin.validate(files(**(old | changes)))


class PageTest(unittest.TestCase):
    def test_native_page_with_or_without_school_data(self):
        manifest = ROOT / "typescript" / "examples" / "demo.checklist" / "manifest.json"
        self.assertEqual(plugin.validate(files() | {"manifest.json": manifest.read_bytes()}), "demo.checklist")
        for valid in (PAGE, PAGE | {"permissions": []}, QUERY | {"format": 6, "execution": "page@1"}):
            self.assertEqual(plugin.validate(files(**valid)), BASE["id"])

    def test_native_page_cannot_bypass_permissions_or_mislabel_execution(self):
        for change in ({"execution": "service@1"}, {"execution": "page@2"}, {"format": 6.0},
                       {"format": 5}, {"inputs": []}, {"samples": []}, {"requests": {}},
                       {"requests": [REQUEST], "dependencies": QUERY["dependencies"]},
                       {"permissions": ["school.query"]}, {"permissions": ["network.request"]},
                       {"requests": [REQUEST, REQUEST], "permissions": ["school.query"],
                        "dependencies": QUERY["dependencies"]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                plugin.validate(files(**(PAGE | change)))
        with self.assertRaises(ValueError):
            plugin.validate(files(**{k: v for k, v in PAGE.items() if k != "requests"}))
        for old in (SERVICE, QUERY):
            with self.assertRaises(ValueError):
                plugin.validate(files(**(old | {"execution": "page@1"})))

    def test_unsigned_cli_still_works_without_site_packages(self):
        cli = [sys.executable, "-B", "-I", "-S", ROOT / "plugin.py"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / plugin.package_name(BASE["id"])
            report = subprocess.check_output([*cli, "build", CHAOXING_PAGE, "--out-dir", tmp])
            self.assertIn(subprocess.check_output([*cli, "check", path]), report)
            for args in (["keygen", Path(tmp) / "dev.pem", "--no-password"], ["check", path]):
                path.write_bytes(b"SDPAGES1" + bytes(200))
                result = subprocess.run([*cli, *args], capture_output=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn(b"pip install cryptography", result.stderr)
                self.assertNotIn(b"Traceback", result.stderr)

    def test_reject_pem_private_key_headers_in_both_sources(self):
        for label in ("PRIVATE KEY", "ENCRYPTED PRIVATE KEY", "EC PRIVATE KEY", "RSA PRIVATE KEY"):
            header = f"-----BEGIN {label}-----"
            manifest = files(**PAGE, name=header)
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "manifest.json.*私钥"):
                plugin.validate(manifest)
            for newline in ("\n", "\r\n", r"\n", r"\r\n"):
                script = f"/*{header}{newline}example*/".encode()
                with self.subTest(label=label, newline=newline), self.assertRaisesRegex(ValueError, "main.js.*私钥"):
                    plugin.validate(files(**PAGE) | {"main.js": script})
        public = b"// PRIVATE KEY documentation\n// -----BEGIN PUBLIC KEY-----\n// -----BEGIN CERTIFICATE-----"
        self.assertEqual(plugin.validate(files(**PAGE) | {"main.js": public}), BASE["id"])


@unittest.skipUnless(importlib.util.find_spec("cryptography"), "signing tests require cryptography")
class SignedPageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="signed pages ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        for name, data in files(**PAGE).items():
            (self.source / name).write_bytes(data)
        self.key = self.root / "dev.pem"
        self.archive = self.root / plugin.package_name(BASE["id"])

    def cli(self, *args, password="", status=0):
        env = dict(os.environ, SDK_TEST_SECRET=password)
        result = subprocess.run([sys.executable, "-B", ROOT / "plugin.py", *args], env=env, capture_output=True)
        for secret in (b"PRIVATE KEY", password.encode()):
            if secret:
                self.assertNotIn(secret, result.stdout + result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stdout

    def test_encrypted_cli_round_trip_and_pin(self):
        password = "ephemeral-test-phrase"
        env = ("--password-env", "SDK_TEST_SECRET")
        self.cli("keygen", self.key, *env, status=2)
        self.assertFalse(self.key.exists())
        output = self.cli("keygen", self.key, *env, password=password)
        self.assertRegex(output, rb"^Signer SHA-256 [0-9a-f]{64}\r?\n$")
        fingerprint = output.split()[-1].decode()
        self.assertTrue(self.key.read_bytes().startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----"))
        build = ("build", self.source, "--out-dir", self.root, "--sign-key", self.key)
        self.cli(*build, status=2)
        self.cli(*build, *env, password="incorrect-test-phrase", status=2)
        self.assertFalse(self.archive.exists())
        report = self.cli(*build, *env, password=password)
        self.assertIn(output, report)
        self.assertIn(hashlib.sha256(self.archive.read_bytes()).hexdigest().encode(), report)
        check = self.cli("check", self.archive, "--signer", fingerprint)
        self.assertEqual(check, self.cli("check", self.archive))
        self.assertIn(check, report)
        self.cli("check", self.archive, "--signer", "0" * 64, status=2)
        self.cli("check", self.source, "--signer", fingerprint, status=2)
        self.archive.write_bytes(plugin.build(self.source)[1])
        self.cli("check", self.archive, "--signer", fingerprint, status=2)

    def test_explicit_key_protection_and_no_overwrite(self):
        self.cli("keygen", self.key, status=2)
        self.assertFalse(self.key.exists())
        self.cli("keygen", self.key, "--no-password")
        if os.name == "posix":
            self.assertEqual(self.key.stat().st_mode & 0o077, 0)
        digest = hashlib.sha256(self.key.read_bytes()).digest()
        self.cli("keygen", self.key, "--no-password", status=2)
        self.assertEqual(hashlib.sha256(self.key.read_bytes()).digest(), digest)
        self.key.rename(self.archive)
        self.cli("build", self.source, "--sign-key", self.archive, "--out-dir", self.root, status=2)
        self.assertEqual(hashlib.sha256(self.archive.read_bytes()).digest(), digest)

    def test_reject_pem_after_newline_conversion_before_writing_package(self):
        plugin.keygen(self.key, None)
        lines = self.key.read_bytes().splitlines()
        for key_eol, source_eol in ((b"\n", b"\n"), (b"\n", b"\r\n"), (b"\r\n", b"\n")):
            with self.subTest(key_eol=key_eol, source_eol=source_eol):
                self.key.write_bytes(key_eol.join(lines) + key_eol)
                (self.source / "main.js").write_bytes(b"/*\n" + source_eol.join(lines) + b"\n*/")
                self.cli("build", self.source, "--sign-key", self.key, "--out-dir", self.root, status=2)
                self.assertFalse(self.archive.exists())

    def test_wire_format_matches_public_key_and_exact_unsigned_zip(self):
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec

        fingerprint = plugin.keygen(self.key, None)
        plugin_id, package = plugin.build(self.source, sign_key=self.key)
        self.assertEqual(package[:8], b"SDPAGES1")
        public_key = serialization.load_der_public_key(package[8:99])
        self.assertIsInstance(public_key.curve, ec.SECP256R1)
        self.assertEqual(fingerprint, hashlib.sha256(package[8:99]).hexdigest())
        size = int.from_bytes(package[99:101], "big")
        self.assertTrue(8 <= size <= 72)
        payload = package[101 + size:]
        self.assertEqual((plugin_id, payload), plugin.build(self.source))
        public_key.verify(package[101:101 + size], package[:99] + payload, ec.ECDSA(hashes.SHA256()))
        self.archive.write_bytes(package)
        self.assertEqual(plugin.inspect_package(self.archive, signer=fingerprint), (plugin_id, package))

    def test_reject_tampering_and_invalid_lengths(self):
        plugin.keygen(self.key, None)
        package = plugin.build(self.source, sign_key=self.key)[1]
        end = 101 + int.from_bytes(package[99:101], "big")
        invalid = [package[:8], package[:100], package[:end], package[:-1], package + b"extra"]
        for offset in (0, 8, 101, end, len(package) - 1):
            invalid.append(package[:offset] + bytes([package[offset] ^ 1]) + package[offset + 1:])
        for size in (0, 7, 73, 256):
            invalid.append(package[:99] + size.to_bytes(2, "big") + package[101:])
        for i, data in enumerate(invalid):
            self.archive.write_bytes(data)
            with self.subTest(case=i), self.assertRaises(ValueError):
                plugin.inspect_package(self.archive)
        self.archive.write_bytes(package.ljust(256 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, "大小"):
            plugin.inspect_package(self.archive)

    def test_signature_does_not_replace_zip_or_manifest_validation(self):
        plugin.keygen(self.key, None)
        with self.assertRaisesRegex(ValueError, "page@1"):
            plugin.build(CHAOXING_PAGE, sign_key=self.key)
        for payload in (plugin.pack(files()), plugin.pack(files(**QUERY)), plugin.pack(files(**PAGE)) + b"extra",
                        plugin.pack(files(**(PAGE | {"execution": "service@1"})))):
            self.archive.write_bytes(plugin._sign_payload(payload, self.key, None))
            with self.assertRaises(ValueError):
                plugin.inspect_package(self.archive)

    def test_reject_other_curves_and_malformed_keys(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec

        key = ec.generate_private_key(ec.SECP384R1())
        self.key.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                               serialization.NoEncryption()))
        with self.assertRaisesRegex(ValueError, "P-256"):
            plugin.build(self.source, sign_key=self.key)
        self.key.write_bytes(b"invalid PEM")
        with self.assertRaisesRegex(ValueError, "PEM"):
            plugin.build(self.source, sign_key=self.key)


if __name__ == "__main__":
    unittest.main()
