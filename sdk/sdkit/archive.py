"""Single-disk ZIP32 reader matching Android's offline plugin format. No extraction."""

import io
import re
import stat
import struct
import zipfile
import zlib
from pathlib import Path

from .contract import DEFS, LIMITS, MANIFEST, Invalid

END = struct.Struct("<4s4H2IH")
CENTRAL = struct.Struct("<4s6H3I5H2I")
LOCAL = struct.Struct("<4s5H3I2H")
DESCRIPTOR = struct.Struct("<4s3I")
EXTRA = struct.Struct("<2H")
DIRECTORIES = ("views/", "resources/")


def size_limit(name):
    if name == MANIFEST:
        return LIMITS["manifestBytes"]
    if name in DIRECTORIES:
        return 0
    if re.fullmatch(DEFS["Card"]["properties"]["view"]["pattern"], name):
        return LIMITS["viewBytes"]
    if re.fullmatch(DEFS["ResourcePath"]["pattern"], name):
        return LIMITS["resourceBytes"]
    raise Invalid("package", "$", "只允许 manifest.json、views/*.json、resources/*.txt 以及对应目录", "ARCHIVE")


def require(condition):
    if not condition:
        raise Invalid("package", "$", "ZIP 记录不一致或含有不支持的元数据", "ARCHIVE")


def check_extra(raw):
    cursor = 0
    while cursor < len(raw):
        require(cursor + EXTRA.size <= len(raw))
        field, length = EXTRA.unpack_from(raw, cursor)
        cursor += EXTRA.size + length
        require(cursor <= len(raw) and field in (0x5455, 0x000A, 0x7875))


def archive_files(raw):
    if not END.size <= len(raw) <= LIMITS["archiveBytes"]:
        raise Invalid("package", "$", "包应为不超过 4 MiB 的 ZIP32 文件", "LIMIT")
    end = len(raw) - END.size
    magic, disk, first, here, count, length, directory, comment = END.unpack_from(raw, end)
    require(magic == b"PK\x05\x06" and disk == first == comment == 0)
    require(1 <= count <= LIMITS["entries"] and here == count and directory + length == end)

    offsets = {}
    names = set()
    total = 0
    pos = directory
    for _ in range(count):
        require(pos + CENTRAL.size <= end)
        (magic, _, _, flags, method, _, _, crc, compressed, size, n, x, note, disk,
         _, attrs, offset) = CENTRAL.unpack_from(raw, pos)
        pos += CENTRAL.size
        require(magic == b"PK\x01\x02" and disk == note == 0 and 1 <= n <= 80 and pos + n + x <= end)
        name_bytes = raw[pos:pos + n]
        require(name_bytes.isascii())
        name = name_bytes.decode("ascii")
        check_extra(raw[pos + n:pos + n + x])
        pos += n + x
        limit = size_limit(name)
        require(name not in names and offset not in offsets)
        names.add(name)
        directory_entry = name in DIRECTORIES
        require(attrs >> 28 in (0, 4 if directory_entry else 8))
        require(not attrs & 0x408 and (directory_entry or not attrs & 0x10))
        require((method == 0 and not flags & ~0x800 and compressed == size) or
                (method == 8 and not flags & ~0x80e))
        total += size
        if size > limit or total > LIMITS["expandedBytes"]:
            raise Invalid(name, "$", "解压大小超限", "LIMIT")
        offsets[offset] = (name, flags, method, (crc, compressed, size))
    require(pos == end)

    pos = 0
    files = {}
    for offset, (name, flags, method, expected) in sorted(offsets.items()):
        require(offset == pos and pos + LOCAL.size <= directory)
        (magic, _, local_flags, local_method, _, _, crc, packed, size, n, x) = LOCAL.unpack_from(raw, pos)
        require(magic == b"PK\x03\x04" and local_flags == flags and local_method == method)
        require((crc, packed, size) == ((0, 0, 0) if flags & 8 else expected))
        crc, packed, size = expected
        pos += LOCAL.size
        require(pos + n + x + packed <= directory and raw[pos:pos + n] == name.encode("ascii"))
        check_extra(raw[pos + n:pos + n + x])
        pos += n + x
        content = raw[pos:pos + packed]
        pos += packed
        if flags & 8:
            require(pos + DESCRIPTOR.size <= directory)
            require(DESCRIPTOR.unpack_from(raw, pos) == (b"PK\x07\x08", *expected))
            pos += DESCRIPTOR.size
        if method == 8:
            stream = zlib.decompressobj(-15)
            try:
                content = stream.decompress(content, size + 1)
            except zlib.error:
                raise Invalid(name, "$", "压缩内容损坏", "ARCHIVE") from None
            require(stream.eof and not stream.unused_data and not stream.unconsumed_tail)
        require(len(content) == size and zlib.crc32(content) == crc)
        if name not in DIRECTORIES:
            files[name] = content
    require(pos == directory)
    return files


def bundle(files):
    """Stable ZIP_STORED bytes. Source payloads are never rewritten."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", allowZip64=False) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, files[name])
    return output.getvalue()


def file_mode(path):
    entry = path.lstat()
    if stat.S_ISLNK(entry.st_mode) or getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise Invalid("package", "$", "不支持符号链接、目录联接等重解析点", "ARCHIVE")
    return entry.st_mode


def read_file(path, limit):
    if not stat.S_ISREG(file_mode(path)):
        raise Invalid("package", "$", "只支持常规文件", "ARCHIVE")
    with path.open("rb") as source:
        raw = source.read(limit + 1)
    if len(raw) > limit:
        raise Invalid(path.name, "$", f"文件不能超过 {limit} 字节", "LIMIT")
    return raw


def project_files(root: Path):
    if not stat.S_ISDIR(file_mode(root)):
        raise Invalid("project", "$", "请指定插件源目录")
    files = {}
    total = 0

    def collect(folder, prefix):
        nonlocal total
        for item in folder.iterdir():
            if stat.S_ISDIR(file_mode(item)):
                if not prefix and item.name in (".git", "dist"):
                    continue
                name = prefix + item.name + "/"
                if name not in DIRECTORIES:
                    raise Invalid("project", "$", "插件目录只允许 views 和 resources 子目录", "ARCHIVE")
                collect(item, name)
            else:
                name = prefix + item.name
                raw = read_file(item, size_limit(name))
                total += len(raw)
                if len(files) >= LIMITS["entries"] or total > LIMITS["expandedBytes"]:
                    raise Invalid(name, "$", "文件数或解压后总字节数超限", "LIMIT")
                files[name] = raw

    collect(root, "")
    return files
