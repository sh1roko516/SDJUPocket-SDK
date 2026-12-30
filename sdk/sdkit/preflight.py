"""Local distribution checks. No network, installation, signing identity or persistent trust."""
import base64
import hashlib
import re
import struct
import subprocess
import tempfile
import time

from .archive import archive_files, read_file
from .contract import LIMITS, PROTOCOL, ROOT, Invalid, document, label, unpack, version

HASH = r"[a-f0-9]{64}"
ID = r"[a-z][a-z0-9]*(\.[a-z][a-z0-9]*)+"
STAMP = r"[1-9][0-9]{12}"
INDEX_LIMIT = 256 * 1024


def check(ok, path, reason):
    if not ok:
        raise Invalid("catalog", path, reason)


def fields(obj, path, required, optional=""):
    required = set(required.split())
    check(isinstance(obj, dict) and required <= obj.keys() <= required.union(optional.split()),
          path, "请检查目录对象中的必需字段和未知字段")


def text(obj, path, name, pattern):
    value = obj[name]
    check(isinstance(value, str) and re.fullmatch(pattern, value), f"{path}.{name}", "字段格式不正确")
    return value


def labels(obj, path, **sizes):
    for name, size in sizes.items():
        check(isinstance(obj[name], str), f"{path}.{name}", "应为文本")
        label(obj[name], size, "catalog", f"{path}.{name}")


def strings(items, path, limit, pattern):
    check(isinstance(items, list) and len(items) <= limit
          and all(isinstance(x, str) and re.fullmatch(pattern, x) for x in items)
          and len(set(items)) == len(items), path, f"应为最多 {limit} 个不重复的合法字符串")


def decode(value, path):
    try:
        if isinstance(value, str):
            data = base64.b64decode(value, validate=True)
            if data and base64.b64encode(data).decode("ascii") == value:
                return data
    except ValueError:
        pass
    raise Invalid("catalog", path, "Base64 无效")


def signature(value, path):
    raw = decode(value, path)
    check(8 <= len(raw) <= 72, path, "签名长度无效")
    return raw


def proof(stream, kind, key, data, sig):
    stream.write(bytes([kind]))
    for field in (key, data, sig):
        stream.write(struct.pack(">I", len(field)))
        stream.write(field)


def verify(stream):
    if not stream.tell():
        return
    stream.write(b"\x00")
    stream.seek(0)
    try:
        result = subprocess.run(["java", str(ROOT / "catalog/VerifyCatalog.java")],
                                stdin=stream, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        raise Invalid("catalog", "$", "请检查 JDK 17 或更新版本是否可用") from None
    check(result.returncode == 0 and result.stdout.strip() == b"verified", "$",
          "目录、轮换授权或插件包验签失败，请核对签名和 JDK 版本")


def load(path, proofs):
    obj = document(read_file(path, INDEX_LIMIT), "catalog")
    check(isinstance(obj, dict), "$", "索引应为 JSON 对象")
    signed = "schema" not in obj
    key = fingerprint = previous = None
    if signed:
        envelope = obj
        fields(envelope, "$", "payload signature", "rotation")
        chunks = envelope["payload"]
        check(isinstance(chunks, list) and chunks and all(isinstance(c, str) and c and
              (len(c) == 512 or i == len(chunks)-1) for i, c in enumerate(chunks)), "$.payload", "签名分段无效")
        payload = decode("".join(chunks), "$.payload")
        obj = document(payload, "catalog")
    fields(obj, "$", "schema source contact review sequence issuedAtMillis expiresAtMillis entries"
           + (" publicKey retiredKeys" if signed else ""), "previousKey" if signed else "")
    if signed:
        key = decode(obj["publicKey"], "$.publicKey")
        fingerprint = hashlib.sha256(key).hexdigest()
        proof(proofs, 1, key, payload, signature(envelope["signature"], "$.signature"))
        strings(obj["retiredKeys"], "$.retiredKeys", 64, HASH)
        check(fingerprint not in obj["retiredKeys"], "$.publicKey", "当前签名密钥已撤销")
        check(("previousKey" in obj) == ("rotation" in envelope), "$.rotation", "轮换信息不完整")
        if "previousKey" in obj:
            old = decode(obj["previousKey"], "$.previousKey")
            previous = hashlib.sha256(old).hexdigest()
            check(previous in obj["retiredKeys"], "$.retiredKeys", "轮换时需要退役前一密钥")
            proof(proofs, 2, old, payload, signature(envelope["rotation"], "$.rotation"))
    source = text(obj, "$", "source", r"[a-z][a-z0-9._-]{0,95}")
    check(source != "local" and source.split(".")[0] not in ("official", "host"), "$.source", "目录来源名保留")
    labels(obj, "$", contact=128, review=256)
    check(obj["schema"] == 1 and type(obj["sequence"]) is int and obj["sequence"] > 0, "$", "格式或序号无效")
    issued = int(text(obj, "$", "issuedAtMillis", STAMP))
    expires = int(text(obj, "$", "expiresAtMillis", STAMP))
    check(0 < expires - issued <= 31 * 86400000, "$.expiresAtMillis", "目录有效期须在 31 天以内")
    obj.update(key=key, fingerprint=fingerprint, previous=previous)
    items = obj["entries"]
    check(isinstance(items, list) and len(items) <= 64, "$.entries", "目录最多 64 个条目")
    authors, hashes, filenames, channels = {}, {}, {}, set()
    for i, item in enumerate(items):
        location = f"$.entries[{i}]"
        validate_entry(item, location, signed, issued)
        slug, name, digest = item["id"], item["file"].lower(), item["sha256"]
        channel = (slug, item["channel"])
        check(channel not in channels and authors.setdefault(slug, item["author"]) == item["author"]
              and hashes.setdefault((slug, item["version"]), digest) == digest
              and filenames.setdefault(name, digest) == digest, location, "渠道重复、作者或文件摘要冲突")
        channels.add(channel)
    for i, item in enumerate(items):
        check(item["status"] != "active" or not blocked(items, item["id"], item["version"]),
              f"$.entries[{i}]", "当前版本已撤回或低于最低安全版本")
    return obj


def validate_entry(item, path, signed, issued):
    fields(item, path, "id name author version file sha256 channel minSafeVersion status category dataUse "
           "changes apiMin apiMax size updatedAtMillis permissions revokedVersions"
           + (" signature" if signed else ""), "reason")
    slug = text(item, path, "id", ID)
    check(len(slug) <= 96 and slug.split(".")[0] not in ("host", "official"), path, "插件 ID 过长或保留")
    name = text(item, path, "file", r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}\.sdplugin")
    check(".." not in name, path + ".file", "请使用同目录下的文件名")
    text(item, path, "sha256", HASH)
    if signed:
        signature(item["signature"], path + ".signature")
    text(item, path, "channel", "stable|preview")
    text(item, path, "status", "active|delisted|revoked")
    check(item["status"] == "active" or "reason" in item, path, "下架或撤回需提供原因")
    if "reason" in item:
        labels(item, path, reason=256)
    labels(item, path, name=64, author=64, category=48, dataUse=256, changes=512)
    check(all(type(item[k]) is int for k in ("apiMin", "apiMax", "size"))
          and 1 <= item["apiMin"] <= item["apiMax"] and 1 <= item["size"] <= LIMITS["archiveBytes"],
          path, "API 范围或包大小无效")
    check(int(text(item, path, "updatedAtMillis", STAMP)) <= issued, path, "更新时间不能晚于签发时间")
    strings(item["permissions"], path + ".permissions", 16, ID)
    check(all(len(p) <= 96 for p in item["permissions"]), path, "权限名过长")
    strings(item["revokedVersions"], path + ".revokedVersions", 32, r"[0-9.]+")
    for v in item["revokedVersions"]:
        version(v, path + ".revokedVersions")
    for k in ("version", "minSafeVersion"):
        version(text(item, path, k, r"[0-9.]+"), path + "." + k)


def revoked(item):
    return set(item["revokedVersions"]) | ({item["version"]} if item["status"] == "revoked" else set())


def number(v):
    return tuple(map(int, v.split(".")))


def blocked(items, slug, value):
    return any(i["id"] == slug and (number(value) < number(i["minSafeVersion"]) or value in revoked(i))
               for i in items)


def policy(items, slug):
    rows = [item for item in items if item["id"] == slug]
    return (max((row["minSafeVersion"] for row in rows), key=number),
            frozenset().union(*(revoked(row) for row in rows)))


def history(old, new):
    check(bool(new["key"]) == bool(old["key"]) and new["source"] == old["source"], "$.source", "来源或签名方式已变更")
    check(new["sequence"] > old["sequence"] and new["issuedAtMillis"] >= old["issuedAtMillis"],
          "$.sequence", "请递增目录序号，签发时间不得回退")
    check(set(old.get("retiredKeys", [])) <= set(new.get("retiredKeys", [])), "$.retiredKeys", "遗漏退役密钥")
    check(old["fingerprint"] in (new["fingerprint"], new["previous"]), "$.publicKey", "缺少原密钥轮换授权")
    items = new["entries"]
    channels = {(i["id"], i["channel"]): i for i in items}
    for index, prior in enumerate(old["entries"]):
        path = f"previous.entries[{index}]"
        slug, value = prior["id"], prior["version"]
        row = channels.get((slug, prior["channel"]))
        check(row and row["author"] == prior["author"], path, "须保留原渠道和作者，下架或撤回时请明确标注")
        check(number(row["version"]) >= number(value), path, "插件版本回退")
        check(all(i["sha256"] == prior["sha256"] for i in items if (i["id"], i["version"]) == (slug, value)),
              path, "同版本内容曾以不同摘要发布")
        check(number(row["minSafeVersion"]) >= number(prior["minSafeVersion"])
              and all(blocked(items, slug, v) for v in revoked(prior)), path, "最低安全版本降低或遗漏历史撤回")


def package(folder, catalog, item, path, proofs):
    try:
        data = read_file(folder / item["file"], LIMITS["archiveBytes"])
    except OSError:
        raise Invalid("catalog", path + ".file", "找不到或无法读取同目录下的包", "REFERENCE") from None
    check(len(data) == item["size"] and hashlib.sha256(data).hexdigest() == item["sha256"],
          path, "插件包大小或摘要与索引不符")
    if catalog["key"]:
        proof(proofs, 3, catalog["key"], data, signature(item["signature"], path + ".signature"))
    manifest, _, _ = unpack(archive_files(data))
    for key, value in {"name": manifest.get("name", manifest["id"]), "id": manifest["id"],
                       "version": manifest["version"], "apiMin": manifest["api"]["min"],
                       "apiMax": manifest["api"]["max"]}.items():
        check(value == item[key], path + "." + key, "插件清单与目录不符")
    check(manifest.get("source", "local") == catalog["source"], path, "插件来源与目录不符")
    check(set(manifest["permissions"]) == set(item["permissions"]), path, "插件权限与目录不符")


def change(old, item):
    if not old:
        return "new"
    if item["status"] != old["status"]:
        return "restored" if item["status"] == "active" else item["status"]
    if item["version"] != old["version"]:
        return "update"
    return "unchanged"


def preflight(path, host_api, previous=None, fingerprint=None):
    check(type(host_api) is int and 1 <= host_api <= PROTOCOL["api"], "--host-api", "目标宿主 API 不受支持")
    # Reuse the exact checked bytes in JCA. Spill large feeds to a temporary file
    # instead of retaining up to 64 whole packages in memory or reopening paths.
    with tempfile.SpooledTemporaryFile(max_size=LIMITS["archiveBytes"]) as proofs:
        new = load(path, proofs)
        check(fingerprint is None or fingerprint == new["fingerprint"], "--fingerprint", "与指定发布者指纹不符")
        old = load(previous, proofs) if previous else None
        if old:
            history(old, new)
        prior = {(i["id"], i["channel"]): i for i in old["entries"]} if old else {}
        entries = []
        for i, item in enumerate(new["entries"]):
            package(path.parent, new, item, f"$.entries[{i}]", proofs)
            before = prior.get((item["id"], item["channel"]))
            previous_permissions = set(before["permissions"]) if before else set()
            compatible = item["apiMin"] <= host_api
            entry = {k: item[k] for k in ("id", "channel", "file", "sha256", "version", "status", "apiMin",
                                           "apiMax", "minSafeVersion", "permissions")}
            entry.update(compatible=compatible, installable=compatible and item["status"] == "active",
                         change=change(before, item), previousVersion=before["version"] if before else None,
                         policyChanged=(policy(old["entries"], item["id"]) != policy(new["entries"], item["id"])
                                        if before else None),
                         previousBlocked=blocked(new["entries"], item["id"], before["version"]) if before else None,
                         addedPermissions=sorted(set(item["permissions"]) - previous_permissions),
                         removedPermissions=sorted(previous_permissions - set(item["permissions"])),
                         revokedVersions=sorted(revoked(item), key=number))
            entries.append(entry)
        verify(proofs)
        now = time.time_ns() // 1_000_000
        check(int(new["issuedAtMillis"]) <= now < int(new["expiresAtMillis"]), "$", "目录尚未生效或已过期")
        return dict(source=new["source"], sequence=new["sequence"], signed=bool(new["key"]),
                    fingerprint=new["fingerprint"], pinned=fingerprint is not None, hostApi=host_api,
                    compatible=all(e["compatible"] or e["status"] != "active" for e in entries), entries=entries)
