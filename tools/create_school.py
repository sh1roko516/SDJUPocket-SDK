"""Create a standalone JVM school project using the locally published adapter API."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "school-starter"
REPO = ROOT / "adapter-api/build/repository"
# Only distribute known inputs. Local credentials, Gradle caches and unrelated publications stay here.
BASE = (".gitignore", ".gitattributes", "LICENSE", "gradlew", "gradlew.bat",
        "gradle/wrapper/gradle-wrapper.jar", "gradle/wrapper/gradle-wrapper.properties")
PROJECT = ("README.md", "settings.gradle.kts", "build.gradle.kts",
           "src/main/kotlin/example/harbor/HarborSchedule.kt",
           "src/main/kotlin/example/harbor/HarborNotices.kt",
           "src/test/kotlin/example/harbor/HarborTest.kt")


def create(out: Path):
    version, = re.findall(r"^adapterApiVersion=(\d+\.\d+\.\d+)$",
                          (ROOT / "gradle.properties").read_text(encoding="utf8"), re.MULTILINE)
    relative = Path("com/sh1roko/sdjupocket/adapter-api") / version
    inputs = {Path(name): ROOT / name for name in BASE}
    inputs.update({Path(name): TEMPLATE / name for name in PROJECT})
    for suffix in (".jar", "-sources.jar", ".module", ".pom"):
        artifact = relative / f"adapter-api-{version}{suffix}"
        source = REPO / artifact
        checksum = (REPO / (str(artifact) + ".sha256")).read_text(encoding="ascii").strip()
        if checksum != hashlib.sha256(source.read_bytes()).hexdigest():
            raise ValueError(f"SDK checksum mismatch: {artifact.name}")
        inputs[Path("vendor/sdk") / artifact] = source

    out.mkdir(parents=True, exist_ok=False)
    for name, source in inputs.items():
        destination = out / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, destination)
    (out / "gradle.properties").write_text(f"adapterApiVersion={version}\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New directory for the adapter project")
    args = parser.parse_args()
    try:
        create(args.out)
    except FileExistsError:
        parser.error(f"Output already exists: {args.out}")
    except (ValueError, OSError) as exc:
        parser.error(f"{exc}. Run ./gradlew :adapter-api:publish in the SDK first.")
    print(f"Created {args.out}. Run ./gradlew check publish from that directory.")
