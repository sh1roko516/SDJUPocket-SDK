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
EXTENDED_FIELDS = FIELDS | {"settings", "inputs", "samples"}
EXECUTABLE_FIELDS = EXTENDED_FIELDS | {"execution"}
FORMAT_FIELDS = {
    1: FIELDS, 2: EXTENDED_FIELDS, 3: EXECUTABLE_FIELDS, 4: EXECUTABLE_FIELDS,
    5: EXECUTABLE_FIELDS | {"requests"}, 6: EXECUTABLE_FIELDS | {"requests"},
}
SETTING_KEY = re.compile(r"[a-z][a-z0-9_-]{0,31}")
RANGE_VALUE = re.compile(r"0|[1-9][0-9]{0,4}")
SETTING_FIELDS = {"key", "title", "type", "default"}
SETTING_EXTRA = {"toggle": set(), "choice": {"options"}, "range": {"min", "max", "step"}, "text": set()}
IDENTIFIER = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+")
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){2}")
MAJOR = re.compile(r"[1-9][0-9]{0,3}")
WINDOWS_DEVICE = re.compile(r"con|prn|aux|nul|(?:com|lpt)[0-9]")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON 对象包含重复字段")
        result[key] = value
    return result


def identifier(value):
    return isinstance(value, str) and len(value) <= 80 and IDENTIFIER.fullmatch(value)


def capability(value):
    if not isinstance(value, str):
        return False
    base, _, major = value.partition("@")
    return identifier(base) and MAJOR.fullmatch(major)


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
        elif not capability(item):
            raise ValueError(f"{key} 中的能力必须使用 名称@主版本 格式")
    if len(set(values)) != len(values):
        raise ValueError(f"{key} 中不允许重复项")


def check_label(value, field, limit=48):
    if (not isinstance(value, str) or not value or value.strip() != value
            or any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in value)
            or len(value.encode("utf-16-le")) > 2 * limit):
        raise ValueError(f"{field} 无效，请检查首尾空白、不可见字符或长度（最多 {limit} 个 UTF-16 单元）")


def check_setting(item):
    kind = item.get("type")
    if not isinstance(kind, str) or kind not in SETTING_EXTRA:
        raise ValueError("设置类型必须是 toggle、choice、range 或 text")
    if item.keys() != SETTING_FIELDS | SETTING_EXTRA[kind]:
        raise ValueError(f"{kind} 设置缺少必填字段或包含未知字段")
    key, default = item["key"], item["default"]
    if not isinstance(key, str) or not SETTING_KEY.fullmatch(key):
        raise ValueError("设置 key 必须以小写字母开头，最长 32 位，只能使用小写字母、数字、下划线或连字符")
    check_label(item["title"], f"{key}.title")
    if not isinstance(default, str):
        raise ValueError(f"{key}.default 必须是字符串")
    if kind == "toggle" and default not in ("true", "false"):
        raise ValueError(f"{key}.default 必须是 true 或 false 字符串")
    if kind == "text" and default:
        check_label(default, f"{key}.default", 80)
    if kind == "choice":
        options = item["options"]
        if not isinstance(options, list) or not 2 <= len(options) <= 8:
            raise ValueError(f"{key}.options 必须含 2 到 8 个选项")
        for option in options:
            check_label(option, f"{key}.options")
        if len(set(options)) != len(options) or default not in options:
            raise ValueError(f"{key} 选项须唯一且包含默认值")
    if kind == "range":
        low, high, step = item["min"], item["max"], item["step"]
        if (any(type(v) is not int for v in (low, high, step))
                or not 0 <= low < high <= 10000 or step <= 0
                or (high - low) % step or (high - low) // step > 100):
            raise ValueError(f"{key} 区间端点须为 0 至 10000 的递增整数，正整数步长均分区间且最多 100 步")
        if (not RANGE_VALUE.fullmatch(default) or not low <= int(default) <= high
                or (int(default) - low) % step):
            raise ValueError(f"{key}.default 须为无前导零且位于刻度上的非负整数字符串")


def check_contributions(manifest):
    settings = manifest["settings"]
    if not isinstance(settings, list) or len(settings) > 16:
        raise ValueError("settings 必须是最多 16 项的数组")
    keys = set()
    for setting in settings:
        if not isinstance(setting, dict):
            raise ValueError("每项设置都必须是对象")
        check_setting(setting)
        if setting["key"] in keys:
            raise ValueError("设置 key 重复")
        keys.add(setting["key"])

    for field, source, label, limit in (("inputs", "requires", "title", 48),
                                        ("samples", "provides", "preview", 120)):
        rows = manifest[field]
        if not isinstance(rows, list) or len(rows) > 8:
            raise ValueError(f"{field} 必须是最多 8 项的数组")
        capabilities = set()
        for row in rows:
            if not isinstance(row, dict) or row.keys() != {"capability", label}:
                raise ValueError(f"{field} 每项必须且只能包含 capability 和 {label}")
            cap = row["capability"]
            if cap not in manifest[source] or cap in capabilities:
                raise ValueError(f"{field} 中的能力必须已在 {source} 中声明且不可重复")
            check_label(row[label], f"{field}.{label}", limit)
            capabilities.add(cap)


def check_requests(manifest):
    rows = manifest["requests"]
    if not isinstance(rows, list) or len(rows) > 8:
        raise ValueError("requests 必须是最多含 8 项的数组")
    if manifest["format"] == 5 and not rows:
        raise ValueError("格式 5 必须声明学校查询")
    if ("school.query" in manifest["permissions"]) != bool(rows):
        raise ValueError("school.query 权限须与学校查询声明一致")
    providers, operations = {}, set()
    services = manifest["requires"] + manifest["provides"]
    for row in rows:
        if not isinstance(row, dict) or row.keys() != {"provider", "session", "operation"}:
            raise ValueError("每项会话请求必须且只能包含 provider、session 和 operation")
        provider, session, operation = row["provider"], row["session"], row["operation"]
        if not isinstance(provider, str) or provider not in manifest["dependencies"]:
            raise ValueError("会话提供者须在 dependencies 中声明")
        if not capability(session) or session in services:
            raise ValueError("会话能力无效或与普通服务重复")
        if not identifier(operation):
            raise ValueError("会话操作标识无效")
        if providers.setdefault(session, provider) != provider:
            raise ValueError("同一会话只能指定一个提供者")
        if (session, operation) in operations:
            raise ValueError("会话操作重复")
        operations.add((session, operation))


def unsigned_integer(value):
    if value.startswith("-"):
        raise ValueError("清单不接受带负号的整数")
    return int(value)


def validate(files):
    for filename, limit in LIMITS.items():
        if len(files[filename]) > limit:
            raise ValueError(f"{filename} 超出 {limit // 1024} KiB")
        text = files[filename].decode("utf-8")
        if text.startswith("\ufeff") or not text.strip():
            raise ValueError(f"{filename} 不可为空或带 BOM")

    manifest = json.loads(files["manifest.json"].decode("utf-8"), object_pairs_hook=unique_object,
                          parse_int=unsigned_integer)
    if (not isinstance(manifest, dict) or type(manifest.get("format")) is not int
            or manifest["format"] not in FORMAT_FIELDS):
        raise ValueError("format 必须是 1 至 6 的整数")
    if manifest.keys() != FORMAT_FIELDS[manifest["format"]]:
        raise ValueError("清单缺少必填字段或包含未知字段，请对照示例")
    if manifest["kind"] != "extension" or manifest["entry"] != "main.js":
        raise ValueError("kind 必须是 extension，entry 必须是 main.js")
    plugin_id = manifest["id"]
    if not identifier(plugin_id) or plugin_id.startswith(("host.", "official.")):
        raise ValueError("插件标识无效或属于保留名称")
    check_label(manifest["name"], "显示名称")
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
    if manifest["format"] >= 2:
        check_contributions(manifest)
    if manifest["format"] >= 3 and b"\x00" in files["main.js"]:
        raise ValueError("可执行插件的 main.js 不能包含原始 U+0000 字符")
    if manifest["format"] == 3:
        if manifest["execution"] != "compute@1":
            raise ValueError("格式 3 的 execution 必须是 compute@1")
        for field in ("permissions", "dependencies", "provides", "requires", "inputs", "samples"):
            if manifest[field]:
                raise ValueError(f"纯计算插件的 {field} 必须为空")
    if manifest["format"] >= 4:
        contract = "page@1" if manifest["format"] == 6 else "service@1"
        if manifest["execution"] != contract:
            raise ValueError(f"格式 {manifest['format']} 的 execution 必须是 {contract}")
        allowed = {"local.storage", "local.events"}
        if manifest["format"] >= 5:
            allowed.add("school.query")
            check_requests(manifest)
        if set(manifest["permissions"]) - allowed:
            raise ValueError("服务插件包含不支持的权限")
        for field, source in (("inputs", "requires"), ("samples", "provides")):
            if len(manifest[field]) != len(manifest[source]):
                raise ValueError(f"服务插件的 {field} 必须完整覆盖 {source}")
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


def package_name(plugin_id):
    # Keep builds portable. No valid ID starts with "_", so escaped names cannot collide.
    prefix = "_" if WINDOWS_DEVICE.fullmatch(plugin_id.partition(".")[0]) else ""
    return f"{prefix}{plugin_id}.sdplugin"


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
            output = args.out_dir / package_name(plugin_id)
            save(output, data)
            print(output)
        elif args.path.is_dir():
            plugin_id, data = build(args.path)
        else:
            plugin_id, data = inspect_package(args.path)
    except NotImplementedError:
        parser.error("不支持此 ZIP 版本或特性，请用预览工具重新打包")
    except (OSError, ValueError, RecursionError, zipfile.BadZipFile) as error:
        parser.error(str(error))
    print(f"{plugin_id}  SHA-256 {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
