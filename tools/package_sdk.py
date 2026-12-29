"""Build the portable component toolkit from a Git revision, then test the archive in isolation."""
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]


def pack(target, revision="HEAD"):
    # Never include the working directory, local settings, untracked examples or release materials.
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        work = Path(tmp)
        source = work / "sources.zip"
        subprocess.run(["git", "archive", "--format=zip", f"--output={source}", revision,
                        "--", "sdk", "LICENSE"], cwd=ROOT, check=True)
        package = work / "component.zip"
        with ZipFile(source) as files, ZipFile(package, "w") as archive:
            for item in sorted(files.infolist(), key=lambda f: f.filename):
                if item.is_dir() or Path(item.filename).name in (".gitignore", ".gitattributes"):
                    continue
                if item.external_attr >> 28 == 0xa:
                    raise ValueError(f"Symbolic link in SDK tree: {item.filename}")
                data = files.read(item)
                info = ZipInfo(item.filename)
                info.create_system = 3
                info.external_attr = (0o100755 if item.filename == "sdk/sdplugin" else 0o100644) << 16
                archive.writestr(info, data)
        with ZipFile(package) as archive:
            archive.extractall(work)
        cli = [sys.executable, "-I", "-B", "sdplugin"]
        sdk = work / "sdk"
        subprocess.run([*cli, "generate", "--check"], cwd=sdk, check=True)
        info = json.loads(subprocess.check_output([*cli, "info"], cwd=sdk))
        # All tests run on the packaged sources, without importing the developer's checkout.
        subprocess.run([sys.executable, "-E", "-B", "-m", "unittest", "discover", "-s", "tests"],
                       cwd=sdk, check=True)
        version = info["sdk"]
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            raise ValueError("Unexpected SDK version")
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        out = target / f"sdjupocket-sdk-{version}.zip"
        os.replace(package, out)
        out.with_suffix(".zip.sha256").write_bytes(f"{digest}  {out.name}\n".encode())
        print(json.dumps({"archive": out.name, "sha256": digest, "info": info}, ensure_ascii=False))


if __name__ == "__main__":
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    pack(dist)
