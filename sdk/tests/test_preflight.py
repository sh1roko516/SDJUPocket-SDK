"""Exercise the publication checks using only local packages and ephemeral identities."""
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from sdkit.archive import bundle, project_files
from sdkit.contract import Invalid, ROOT
from sdkit.preflight import preflight


class PreflightTest(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.folder = Path(sandbox.name)
        self.index = self.folder / "index.json"
        self.old = self.folder / "old.json"
        self.now = time.time_ns() // 1_000_000
        self.item = self.example("exam-countdown")
        self.catalog = dict(schema=1, source="community.examples", contact="示例", review="示例",
                            sequence=2, issuedAtMillis=str(self.now), expiresAtMillis=str(self.now+60000),
                            entries=[self.item])

    def example(self, name):
        files = project_files(ROOT / "examples" / name)
        manifest = json.loads(files["manifest.json"])
        data = bundle(files)
        (self.folder / (name + ".sdplugin")).write_bytes(data)
        return dict(id=manifest["id"], name=manifest["name"], version=manifest["version"], author="开发者",
                    apiMin=manifest["api"]["min"], apiMax=manifest["api"]["max"], channel="stable",
                    permissions=manifest["permissions"], category="学习", dataUse="本地", changes="首次发布",
                    status="active", minSafeVersion="0.1.0", updatedAtMillis=str(self.now-90000),
                    revokedVersions=[], size=len(data), file=name+".sdplugin", sha256=hashlib.sha256(data).hexdigest())

    def previous(self, **changes):
        old = dict(self.catalog, sequence=1, issuedAtMillis=str(self.now-60000), expiresAtMillis=str(self.now-1000),
                   entries=[dict(self.item, **changes)])
        self.old.write_text(json.dumps(old), "utf-8")
        return self.old

    def run_check(self, **kwargs):
        self.index.write_text(json.dumps(self.catalog), "utf-8")
        return preflight(self.index, 6, **kwargs)

    def test_compatibility_and_exit_status(self):
        self.catalog["entries"].append(self.example("week-schedule"))
        report = self.run_check()
        self.assertTrue(report["compatible"])
        self.assertFalse(report["signed"])
        proc = subprocess.run([sys.executable, "-B", ROOT / "sdplugin", "preflight", self.index,
                               "--host-api", "5", "--json"], capture_output=True)
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        self.assertFalse(report["compatible"])
        self.assertEqual([e["installable"] for e in report["entries"]], [True, False])

    def test_exam_summary_needs_api_seven_but_old_cards_remain_installable(self):
        self.catalog["entries"].append(self.example("exam-summary"))
        old = self.run_check()
        self.assertFalse(old["compatible"])
        self.assertEqual([True, False], [entry["installable"] for entry in old["entries"]])
        self.assertTrue(preflight(self.index, 7)["compatible"])

    def test_cardless_mapping_uses_api_eight(self):
        self.catalog["entries"].append(self.example("table-mapping"))
        self.run_check()
        self.assertEqual([True, False], [entry["installable"] for entry in preflight(self.index, 7)["entries"]])
        self.assertTrue(preflight(self.index, 8)["compatible"])

    def test_manifest_and_index_must_agree(self):
        for field, value in [("id", "other.id"), ("name", "另一个"), ("version", "0.2.0"), ("permissions", []),
                             ("size", 1), ("apiMax", 3), ("sha256", "a"*64), ("file", "../exam-countdown.sdplugin")]:
            self.catalog["entries"] = [dict(self.item, **{field: value})]
            with self.subTest(field=field), self.assertRaises(Invalid):
                self.run_check()
        self.catalog["entries"] = [self.item]
        self.catalog["source"] = "other"
        with self.assertRaises(Invalid):
            self.run_check()

    def test_bad_metadata(self):
        for meta in [dict(signature="abc"), dict(sequence="1"), dict(entries=[self.item, self.item]),
                     dict(source="local"), dict(issuedAtMillis=str(self.now+50000)),
                     dict(expiresAtMillis=str(self.now)), dict(retiredKeys=[])]:
            self.index.write_text(json.dumps(dict(self.catalog, **meta)), "utf-8")
            with self.subTest(fields=meta.keys()), self.assertRaises(Invalid):
                preflight(self.index, 6)
        with self.assertRaises(Invalid):
            self.run_check(fingerprint="0"*64)
        (self.folder / self.item["file"]).unlink()
        with self.assertRaises(Invalid):
            self.run_check()

    def test_previous_may_expire_and_omit_assets(self):
        old = self.previous(version="0.0.9", status="revoked", reason="安全", file="old.sdplugin")
        report = self.run_check(previous=old)
        self.assertEqual(report["entries"][0]["change"], "restored")
        entry = report["entries"][0]
        self.assertEqual(entry["previousVersion"], "0.0.9")
        self.assertTrue(entry["previousBlocked"])
        self.assertEqual(entry["addedPermissions"], [])
        self.item["status"] = "delisted"
        self.item["reason"] = "停止分发"
        self.assertFalse(self.run_check(previous=old)["entries"][0]["installable"])

    def test_previous_version_and_permission_delta(self):
        old = self.previous(version="0.0.8", minSafeVersion="0.0.1", permissions=["schedule.next.read"])
        self.item["minSafeVersion"] = "0.0.1"
        item = self.run_check(previous=old)["entries"][0]
        self.assertFalse(item["previousBlocked"])
        self.assertEqual(item["addedPermissions"], ["academic.exams.read"])
        self.assertEqual(item["removedPermissions"], ["schedule.next.read"])
        self.item["minSafeVersion"] = "0.0.0"
        with self.assertRaises(Invalid):
            self.run_check(previous=old)

    def test_policy_change_in_preview_affects_unchanged_stable_release(self):
        old = self.previous()
        self.assertFalse(self.run_check(previous=old)["entries"][0]["policyChanged"])
        self.catalog["entries"].append(dict(self.item, channel="preview", revokedVersions=["0.2.1"]))
        stable, preview = self.run_check(previous=old)["entries"]
        self.assertEqual(stable["change"], "unchanged")
        self.assertTrue(stable["policyChanged"])
        self.assertFalse(stable["previousBlocked"])
        self.assertIsNone(preview["policyChanged"])

    def test_no_rewrite_downgrade_or_lost_revocation(self):
        for changes in [dict(version="0.2.0"), dict(sha256="0"*64), dict(author="换人"), dict(channel="preview"),
                        dict(status="revoked", reason="撤回"), dict(revokedVersions=["0.2.0"])]:
            with self.subTest(changes=changes), self.assertRaises(Invalid):
                self.run_check(previous=self.previous(**changes))
        self.catalog["sequence"] = 1
        with self.assertRaises(Invalid):
            self.run_check(previous=self.previous())
        self.catalog["sequence"] = 2
        with self.assertRaises(Invalid):
            self.run_check(previous=self.index)

    def test_history_rejects_rewrites_across_channels(self):
        old = self.previous(version="0.0.9", sha256="a"*64, status="delisted", reason="停止")
        self.catalog["entries"].append(dict(self.item, channel="preview", version="0.0.9",
                                            status="delisted", reason="停止"))
        with self.assertRaisesRegex(Invalid, "同版本"):
            self.run_check(previous=old)

    def test_withdrawal_covers_other_channels(self):
        self.catalog["entries"].append(dict(self.item, channel="preview", status="revoked", reason="安全"))
        with self.assertRaisesRegex(Invalid, "已撤回"):
            self.run_check()
        self.item.update(status="delisted", reason="停止分发")
        report = self.run_check()
        self.assertEqual(report["entries"][1]["revokedVersions"], ["0.1.0"])
        self.assertFalse(any(e["installable"] for e in report["entries"]))

    @unittest.skipUnless(shutil.which("java"), "Signed feeds require JDK 17+")
    def test_signed_example_verified_with_expected_fingerprint(self):
        signed = subprocess.check_output(["java", ROOT / "catalog/SignCatalog.java",
                                          ROOT / "catalog/example.properties", self.folder, self.index, "--demo"],
                                         stderr=subprocess.PIPE)
        pin = signed.splitlines()[0].decode().split()[-1]
        report = preflight(self.index, 6, fingerprint=pin)
        self.assertEqual(report["fingerprint"], pin)
        self.assertTrue(report["signed"] and report["pinned"])
        with self.assertRaises(Invalid):
            preflight(self.index, 6, fingerprint="0"*64)
        envelope = json.loads(self.index.read_bytes())
        raw = bytearray(base64.b64decode(envelope["signature"]))
        raw[-1] ^= 1
        envelope["signature"] = base64.b64encode(raw).decode()
        self.index.write_text(json.dumps(envelope), "utf-8")
        with self.assertRaisesRegex(Invalid, "验签失败"):
            preflight(self.index, 6)
