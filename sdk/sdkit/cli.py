"""Portable, offline command line for declarative plugins."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from .archive import archive_files, bundle, project_files, read_file
from .contract import CAPABILITIES, DEFS, LIMITS, MANIFEST, PROTOCOL, ROOT, Invalid, document, unpack
from .generate import generate
from .preflight import preflight
from .preview import DEFAULT_TIME, FIXTURES, clock, preview

TEMPLATES = ("declarative", "hello-world", "exam-countdown", "gpa-summary", "next-course",
             "campus-agenda", "study-focus", "quick-note", "assignment-focus", "week-schedule", "exam-summary",
             "table-mapping")


def parser():
    cli = argparse.ArgumentParser(prog="sdplugin", description="口袋电机离线声明式插件开发工具")
    cli.add_argument("--version", action="version", version="sdplugin " + PROTOCOL["sdk"])
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("info", help="以 JSON 列出本机 SDK 版本、API 范围、数据能力、模板和预览场景")
    create = commands.add_parser("create", help="从离线模板创建新目录")
    create.add_argument("path", type=Path)
    create.add_argument("--template", choices=TEMPLATES, default="declarative",
                        help="默认 declarative 为考试倒计时，hello-world 为零权限示例，next-course 为课程卡，"
                             "campus-agenda 为页面，study-focus 为可配置卡片，quick-note 为无权限便签，assignment-focus 为待交作业，"
                             "week-schedule 为本周课表，exam-summary 为完整考试摘要，table-mapping 为表头映射")
    check = commands.add_parser("check", help="校验项目或插件包")
    check.add_argument("path", type=Path)
    inspect = commands.add_parser("inspect", help="校验插件包并输出来源、能力、权限和原始包摘要")
    inspect.add_argument("path", type=Path)
    release = commands.add_parser("preflight", help="离线核对索引、签名、逐包清单、升级历史和 API 兼容性")
    release.add_argument("path", type=Path, help="新索引，与待发布的 .sdplugin 包放在同一目录")
    release.add_argument("--host-api", type=int, choices=range(1, PROTOCOL["api"] + 1),
                         default=PROTOCOL["api"], help="目标宿主支持的最高 API，默认当前 SDK 上限")
    release.add_argument("--previous", type=Path, help="同一来源上一份已确认的索引，可过期")
    release.add_argument("--fingerprint", help="指定当前签名公钥的完整 SHA-256 小写指纹")
    release.add_argument("--json", action="store_true", help="输出 JSON 报告（默认）")
    for name, description in [("dev", "输出离线 HTML 预览"), ("build", "生成可复现的未签名包")]:
        command = commands.add_parser(name, help=description)
        command.add_argument("path", type=Path)
        command.add_argument("--out-dir", type=Path, default=Path("dist"))
        if name == "dev":
            group = command.add_mutually_exclusive_group()
            group.add_argument("--fixture", choices=FIXTURES, default="exams-empty")
            group.add_argument("--replay", help="以逗号分隔的场景列表，最多 16 帧")
            command.add_argument("--settings", type=Path, help="从独立 JSON 文件读取卡片和页面的模拟设置，最多 64 KiB")
            command.add_argument("--at", default=DEFAULT_TIME, help="带时区的 ISO 8601 合成时钟")
    gen = commands.add_parser("generate", help="从 schema.json 生成编辑器声明和参考文档")
    gen.add_argument("--check", action="store_true", help="仅检查是否过期")
    return cli


def create_project(path, template):
    source = ROOT / "examples" / ("exam-countdown" if template == "declarative" else template)
    files = project_files(source)
    manifest, _, _ = unpack(files)
    slug = re.sub("[^a-z0-9]", "", path.name.lower())[:80] or "demo"
    manifest["id"] = "local." + (slug if slug[0].isalpha() else "p" + slug)
    if "pages" in manifest:
        longest = max(len(p["id"]) for p in manifest["pages"])
        manifest["id"] = manifest["id"][:96 - len("/page.") - longest]
    manifest["source"] = "local"
    files[MANIFEST] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    unpack(files)
    path.mkdir(parents=True, exist_ok=False)
    for name, raw in files.items():
        target = path / name
        target.parent.mkdir(exist_ok=True)
        with target.open("xb") as stream:
            stream.write(raw)
    return {"project": str(path), "id": manifest["id"], "permissions": manifest["permissions"]}


def write_output(target, data):
    target.parent.mkdir(parents=True, exist_ok=True)
    # A failure during generation must leave the previous build intact.
    output = NamedTemporaryFile(dir=target.parent, delete=False)
    temporary = Path(output.name)
    try:
        with output:
            output.write(data)
        temporary.replace(target)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def execute(options):
    if options.command == "info":
        return {
            "sdk": PROTOCOL["sdk"],
            "kind": PROTOCOL["kind"],
            "api": {"min": DEFS["Api"]["properties"]["min"]["minimum"], "max": PROTOCOL["api"]},
            "capabilities": {
                name: {"since": int(spec["since"]), "version": spec["version"], "permission": spec["permission"]}
                for name, spec in CAPABILITIES.items()
            },
            "templates": TEMPLATES,
            "fixtures": FIXTURES,
        }
    if options.command == "generate":
        generate(options.check)
        return {"generated": ["API.md", "sdplugin.d.ts"], "checkOnly": options.check}
    path = options.path
    if options.command == "preflight":
        return preflight(path, options.host_api, options.previous, options.fingerprint)
    if options.command == "create":
        return create_project(path, options.template)
    if options.command == "inspect" or (options.command == "check" and not path.is_dir()):
        raw = read_file(path, LIMITS["archiveBytes"])
    else:
        files = project_files(path)
        if MANIFEST not in files:
            raise Invalid(MANIFEST, "$", "插件目录缺少清单", "REFERENCE")
        raw = bundle(files)
    project = unpack(archive_files(raw))
    manifest, _, _ = project
    # Report only the capabilities usable within this package's declared compatibility range.
    support = {"api": min(PROTOCOL["api"], manifest["api"]["max"])}
    support.update({key: api["version"] for key, api in CAPABILITIES.items()
                    if int(api["since"]) <= manifest["api"]["min"]})
    summary = {key: manifest[key] for key in ("id", "version", "api", "requires", "permissions", "network")}
    summary.update(source=manifest.get("source", "local"), cards=[card["id"] for card in manifest["cards"]],
                   sdkSupport=support,
                   authorization="unknown" if manifest["permissions"] else "none",
                   sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
    if "tableMappings" in manifest:
        summary["tableMappings"] = manifest["tableMappings"]
    if "pages" in manifest:
        summary["pages"] = [p["id"] for p in manifest["pages"]]
    configurable = {c["id"]: c["settings"]["version"] for c in manifest["cards"] if "settings" in c}
    if configurable:
        summary["settingsVersions"] = configurable
    if options.command in ("build", "dev"):
        stem = path.absolute().name
        if options.command == "dev":
            fixtures = options.replay.split(",") if options.replay is not None else [options.fixture]
            settings = document(read_file(options.settings, 65536), "--settings") if options.settings else None
            data, summary["frames"] = preview(project, fixtures, clock(options.at), settings)
            target = options.out_dir / (stem + ".preview.html")
        else:
            data = raw
            target = options.out_dir / (stem + ".sdplugin")
        write_output(target, data)
        summary["output"] = str(target)
    return summary


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    options = parser().parse_args()
    try:
        result = execute(options)
        print(json.dumps(result, ensure_ascii=False))
        if options.command == "preflight" and not result["compatible"]:
            print("活动条目需要更高版本的宿主 API，请检查报告中的 compatible 字段。", file=sys.stderr)
            return 1
        return 0
    except Invalid as error:
        print(error, file=sys.stderr)
        return 1
    except FileExistsError:
        print("目标已存在，请选择新目录。", file=sys.stderr)
        return 3
    except OSError as error:
        print(f"文件操作失败（{error.errno}），请检查路径、读写权限和磁盘空间。", file=sys.stderr)
        return 3
