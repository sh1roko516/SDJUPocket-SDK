"""Offline builder for the extension preview. Never evaluates plugin source."""

import argparse
import hashlib
import io
import json
import re
import unicodedata
import zipfile
from pathlib import Path
from tempfile import NamedTemporaryFile


LIMITS = {"manifest.json": 64 * 1024, "main.js": 128 * 1024}
FIELDS = {
    "format", "kind", "id", "name", "version", "provides", "requires",
    "dependencies", "permissions", "entry",
}
IDENTIFIER = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+")
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){2}")
MAJOR = re.compile(r"[1-9][0-9]{0,3}")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON 对象包含重复字段")
        result[key] = value
    return result


def identifier(value):
    return isinstance(value, str) and len(value) <= 80 and IDENTIFIER.fullmatch(value)


def check_version(value):
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        raise ValueError("版本必须为三段整数，每段 0 到 9999，不能有前导零")


def check_list(key, values):
    if not isinstance(values, list) or len(values) > 32:
        raise ValueError(f"{key} 必须是最多 32 项的数组")
    for item in values:
        if not isinstance(item, str):
            raise ValueError(f"{key} 数组只接受字符串")
        if key == "permissions":
            if not identifier(item):
                raise ValueError("权限标识无效")
        else:
            base, _, major = item.partition("@")
            if not identifier(base) or not MAJOR.fullmatch(major):
                raise ValueError(f"{key} 中的能力必须使用 名称@主版本 格式")
    if len(set(values)) != len(values):
        raise ValueError(f"{key} 中不允许重复项")


def validate(files):
    for filename, limit in LIMITS.items():
        if len(files[filename]) > limit:
            raise ValueError(f"{filename} 超出 {limit // 1024} KiB")
        text = files[filename].decode("utf-8")
        if text.startswith("\ufeff") or not text.strip():
            raise ValueError(f"{filename} 不可为空或带 BOM")

    manifest = json.loads(files["manifest.json"].decode("utf-8"), object_pairs_hook=unique_object)
    if not isinstance(manifest, dict) or manifest.keys() != FIELDS:
        raise ValueError("清单缺少必填字段或包含未知字段，请对照示例")
    if type(manifest["format"]) is not int or manifest["format"] != 1:
        raise ValueError("format 必须是整数 1")
    if manifest["kind"] != "extension" or manifest["entry"] != "main.js":
        raise ValueError("kind 必须是 extension，entry 必须是 main.js")
    plugin_id = manifest["id"]
    if not identifier(plugin_id) or plugin_id.startswith(("host.", "official.")):
        raise ValueError("插件标识无效或属于保留名称")
    name = manifest["name"]
    if (not isinstance(name, str) or not name or name.strip() != name
            or any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in name)
            or len(name.encode("utf-16-le")) > 96):
        raise ValueError("显示名称无效，请检查首尾空白、不可见字符或长度")
    check_version(manifest["version"])
    for field in ("provides", "requires", "permissions"):
        check_list(field, manifest[field])
    if set(manifest["requires"]).intersection(manifest["provides"]):
        raise ValueError("不能同时提供和依赖同一能力")
    dependencies = manifest["dependencies"]
    if not isinstance(dependencies, dict) or len(dependencies) > 16:
        raise ValueError("dependencies 必须是最多 16 项的对象")
    for dependency, minimum in dependencies.items():
        if not identifier(dependency) or dependency == plugin_id:
            raise ValueError("依赖标识无效或指向插件自身")
        check_version(minimum)
    return plugin_id


def read_limited(path, limit):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path.name} 必须是普通文件")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path.name} 超出大小限制")
    return data


def pack(files):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for filename in LIMITS:
            item = zipfile.ZipInfo(filename, (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, files[filename], compress_type=zipfile.ZIP_STORED)
    return output.getvalue()


def build(directory):
    files = {name: read_limited(directory / name, limit) for name, limit in LIMITS.items()}
    return validate(files), pack(files)


def inspect_package(path):
    # Only this tool's reproducible ZIP profile is accepted. Never extract to disk.
    data = read_limited(path, sum(LIMITS.values()) + 1024)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if archive.namelist() != list(LIMITS):
            raise ValueError("包内必须依次为 manifest.json 和 main.js")
        for item in archive.infolist():
            if (item.compress_type != zipfile.ZIP_STORED or item.flag_bits
                    or item.compress_size != item.file_size or item.file_size > LIMITS[item.filename]):
                raise ValueError("请用预览工具重新打包，检查文件大小和存储方式")
        files = {name: archive.read(name) for name in LIMITS}
    if pack(files) != data:
        raise ValueError("包内容与可复现格式不一致")
    return validate(files), data


def save(output, data):
    output.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(dir=output.parent, delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(data)
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="检查或打包插件预览，仅读取本地文件")
    commands = parser.add_subparsers(dest="command", required=True)
    compile_package = commands.add_parser("build", help="由源目录生成可复现的 .sdplugin")
    compile_package.add_argument("path", type=Path)
    compile_package.add_argument("--out-dir", type=Path, default=Path("dist/platform-preview"))
    check = commands.add_parser("check", help="检查源目录或预览工具生成的 .sdplugin")
    check.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            plugin_id, data = build(args.path)
            output = args.out_dir / f"{plugin_id}.sdplugin"
            save(output, data)
            print(output)
        elif args.path.is_dir():
            plugin_id, data = build(args.path)
        else:
            plugin_id, data = inspect_package(args.path)
    except (OSError, ValueError, RecursionError, zipfile.BadZipFile) as error:
        parser.error(str(error))
    print(f"{plugin_id}  SHA-256 {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
