"""The checked-in schema defines the supported fields. Cross-file checks live here."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schema.json").read_text(encoding="utf-8"))
DEFS = SCHEMA["$defs"]
PROTOCOL = SCHEMA["x-protocol"]
LIMITS = PROTOCOL["limits"]
MANIFEST = "manifest.json"
EXAMS = "academic.exams"
COURSES = "schedule.next"
ASSIGNMENTS = "study.assignments"
WEEK = "schedule.week"
EXAM_SUMMARY = "academic.exams.summary"
NODE_CAPABILITIES = {"nextExam": EXAMS, "button": EXAMS, "nextCourse": COURSES,
                     "nextAssignment": ASSIGNMENTS, "scheduleWeek": WEEK, "examSummary": EXAM_SUMMARY}
CAPABILITIES = {c["id"]: c for c in PROTOCOL["capabilities"] if c["id"] in NODE_CAPABILITIES.values()}


class Invalid(ValueError):
    """Only report known fields and reasons. Never copy the failed value into a log."""

    def __init__(self, file, path, reason, code="FIELD"):
        self.code = code
        self.file = file
        self.path = path
        super().__init__(f"{file} {path} [{code}] {reason}。建议{PROTOCOL['errors'][code][1]}")


def units(value):
    return len(value.encode("utf-16-le", "surrogatepass")) // 2


# Unicode 16.0 Cc, Cs, Cf, line and paragraph separators.
# Match the Android importer even on Python versions with older Unicode databases.
_CONTROLS = (
    r"\x00-\x1F\x7F-\x9F\uD800-\uDFFF\u2028\u2029"
    r"\xAD\u0600-\u0605\u061C\u06DD\u070F\u0890\u0891\u08E2\u180E"
    r"\u200B-\u200F\u202A-\u202E\u2060-\u2064\u2066-\u206F\uFEFF\uFFF9-\uFFFB"
    r"\U000110BD\U000110CD\U00013430-\U0001343F\U0001BCA0-\U0001BCA3"
    r"\U0001D173-\U0001D17A\U000E0001\U000E0020-\U000E007F"
)
TITLE_CONTROLS = re.compile("[" + _CONTROLS + "]")
FORBIDDEN = re.compile("[<>" + _CONTROLS + "]")


def label(text, maximum, file, path):
    if not text.strip() or units(text) > maximum or FORBIDDEN.search(text):
        raise Invalid(file, path, f"应为非空单行纯文本，最多 {maximum} 个 UTF-16 码元")


def document(raw, file):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise Invalid(file, "$", "JSON 字段名重复", "JSON")
            result[key] = value
        return result

    def unsigned(value):
        if not value.isascii() or not value.isdigit() or len(value) > 10 or int(value) > LIMITS["integer"]:
            raise Invalid(file, "$", "只允许 0 至 2147483647 的十进制整数", "JSON")
        return int(value)

    try:
        root = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                          parse_int=unsigned, parse_constant=unsigned, parse_float=unsigned)
    except UnicodeDecodeError as error:
        raise Invalid(file, "$", f"第 {error.start + 1} 个字节处 UTF-8 编码无效", "JSON") from None
    except json.JSONDecodeError as error:
        raise Invalid(file, "$", f"JSON 第 {error.lineno} 行第 {error.colno} 列格式错误", "JSON") from None
    except RecursionError:
        raise Invalid(file, "$", "JSON 嵌套层数超限", "LIMIT") from None

    remaining = LIMITS["jsonValues"]

    def visit(value, depth):
        nonlocal remaining
        remaining -= 1
        if depth > LIMITS["jsonDepth"] or remaining < 0:
            raise Invalid(file, "$", "JSON 嵌套或值数量超限", "LIMIT")
        if isinstance(value, dict):
            for key, item in value.items():
                if units(key) > LIMITS["stringUnits"]:
                    raise Invalid(file, "$", "字段名过长", "LIMIT")
                visit(item, depth + 1)
        elif isinstance(value, list):
            for item in value:
                visit(item, depth + 1)
        elif isinstance(value, str):
            if units(value) > LIMITS["stringUnits"]:
                raise Invalid(file, "$", "字符串过长", "LIMIT")
        elif type(value) is not int:
            raise Invalid(file, "$", "不支持布尔值和 null", "JSON")

    visit(root, 1)
    return root


def resolve(schema):
    return DEFS[schema["$ref"].split("/")[-1]] if "$ref" in schema else schema


def validate(value, schema, file, path="$"):
    """Validate the closed subset of JSON Schema used by schema.json, including View unions."""
    schema = resolve(schema)
    if "type" not in schema:
        discriminator = schema.get("x-discriminator", "type")
        if isinstance(value, dict):
            for branch in schema["oneOf"]:
                if value.get(discriminator) in resolve(branch)["properties"][discriminator]["enum"]:
                    return validate(value, branch, file, path)
        if discriminator == "target":
            raise Invalid(file, path + ".target", "表格导入目标仅支持 schedule 或 exams")
        reason = "不支持此设置类型" if schema is DEFS["SettingField"] else "不支持此组件，视图必须是内联树，不能引用其他视图"
        raise Invalid(file, path + ".type", reason)
    kind = schema["type"]
    if type(value) is not {"integer": int, "array": list, "object": dict, "string": str, "boolean": bool}[kind]:
        raise Invalid(file, path, f"字段类型应为 {kind}")
    if ("const" in schema and value != schema["const"]) or ("enum" in schema and value not in schema["enum"]):
        raise Invalid(file, path, schema["description"] + "取值不受支持")
    if kind == "object":
        fields = schema["properties"]
        for name in schema["required"]:
            if name not in value:
                raise Invalid(file, f"{path}.{name}", "缺少必需字段")
        for name, item in value.items():
            if name not in fields:
                field = name if re.fullmatch("[a-zA-Z][a-zA-Z0-9_.-]{0,47}", name) else "?"
                raise Invalid(file, f"{path}.{field}", "未知字段，清单和视图拒绝额外字段")
            validate(item, fields[name], file, f"{path}.{name}")
        if "oneOf" in schema and sum(set(b["required"]) <= value.keys() for b in schema["oneOf"]) != 1:
            raise Invalid(file, path, "text 与 resource 必须且只能填写一个")
    elif kind == "array":
        low, high = schema.get("minItems", 0), schema["maxItems"]
        if not low <= len(value) <= high:
            raise Invalid(file, path, f"条目数量应为 {low} 至 {high}", "LIMIT")
        for index, item in enumerate(value):
            validate(item, schema["items"], file, f"{path}[{index}]")
        if schema.get("uniqueItems") and len(set(value)) != len(value):
            raise Invalid(file, path, "列表含有重复项")
    elif kind == "string":
        if schema.get("x-plain"):
            label(value, schema["maxLength"], file, path)
            if "pattern" in schema and not re.fullmatch(schema["pattern"], value):
                raise Invalid(file, path, schema["description"])
        elif units(value) > schema.get("maxLength", LIMITS["stringUnits"]) or not re.fullmatch(
            schema.get("pattern", r"(?s).*"), value
        ):
            raise Invalid(file, path, schema["description"])
    elif kind == "integer" and not schema["minimum"] <= value <= schema["maximum"]:
        raise Invalid(file, path, f"整数范围应为 {schema['minimum']} 至 {schema['maximum']}",
                      "INCOMPATIBLE" if path.startswith("$.api.") else "FIELD")


def version(value, path):
    pattern = DEFS["Manifest"]["properties"]["version"]["pattern"]
    if not re.fullmatch(pattern, value):
        raise Invalid(MANIFEST, path, "版本必须是三段非负整数")
    parts = tuple(map(int, value.split(".")))
    if max(parts) > LIMITS["integer"]:
        raise Invalid(MANIFEST, path, "版本号每段不能超过 2147483647")
    return parts


def settings_for(card, path, minimum):
    if "settings" not in card:
        return {}
    if minimum < 4:
        raise Invalid(MANIFEST, path, "卡片设置要求 api.min 至少为 4", "INCOMPATIBLE")

    def unique(items, location):
        ids, labels = {}, set()
        for index, item in enumerate(items):
            name = item["label"].strip()
            if item["id"] in ids or name in labels:
                raise Invalid(MANIFEST, f"{location}[{index}]", "标识或标题重复")
            labels.add(name)
            ids[item["id"]] = item
        return ids

    fields = unique(card["settings"]["fields"], path + ".fields")
    for index, field in enumerate(fields.values()):
        if field["type"] == "choice":
            location = f"{path}.fields[{index}]"
            options = unique(field["options"], location + ".options")
            if field["default"] not in options:
                raise Invalid(MANIFEST, location + ".default", "默认值必须为单选项标识", "REFERENCE")
    return fields


def valid_condition(field, value):
    if field["type"] == "toggle":
        return value in ("on", "off")
    return field["type"] == "choice" and any(value == item["id"] for item in field["options"])


def unpack(files):
    """Validate a byte snapshot once. Do not follow paths from plugin data on disk."""
    def required(name, path):
        if name not in files:
            raise Invalid(MANIFEST, path, "找不到声明的文件", "REFERENCE")
        return files[name]

    manifest = document(required(MANIFEST, "$"), MANIFEST)
    validate(manifest, DEFS["Manifest"], MANIFEST)
    version(manifest["version"], "$.version")
    api = manifest["api"]
    if api["min"] > api["max"]:
        raise Invalid(MANIFEST, "$.api", "API 下限不能超过上限", "INCOMPATIBLE")
    if "tableMappings" in manifest:
        if api["min"] < 8:
            raise Invalid(MANIFEST, "$.tableMappings", "表头映射要求 api.min 至少为 8", "INCOMPATIBLE")
        titles = set()
        for i, mapping in enumerate(manifest["tableMappings"]):
            path = f"$.tableMappings[{i}]"
            key = mapping["target"], mapping["title"]
            if key in titles:
                raise Invalid(MANIFEST, path + ".title", "同一导入目标的映射标题重复")
            titles.add(key)
            columns = mapping["columns"].values()
            if len(set(columns)) != len(columns):
                raise Invalid(MANIFEST, path + ".columns", "同一映射内的源列名重复")
    elif not manifest["cards"]:
        raise Invalid(MANIFEST, "$.cards", "未提供表头映射时至少需要一张卡片", "LIMIT")
    dependencies = manifest["requires"]
    if set(manifest["permissions"]) != {CAPABILITIES[key]["permission"] for key in dependencies}:
        raise Invalid(MANIFEST, "$.permissions", "权限和依赖须同时声明或省略对应项", "DEPENDENCY")
    for key, bounds in dependencies.items():
        capability = CAPABILITIES[key]
        path = "$.requires." + key
        if api["min"] < int(capability["since"]):
            raise Invalid(MANIFEST, path, f"该能力要求 api.min 至少为 {capability['since']}", "INCOMPATIBLE")
        low, high = bounds[2:].split(" <")
        if not version(low, path) <= version(capability["version"], path) < version(high, path):
            raise Invalid(MANIFEST, path, f"能力范围必须覆盖 {capability['version']}", "INCOMPATIBLE")

    resources = {}
    for index, name in enumerate(manifest.get("resources", [])):
        try:
            text = required(name, f"$.resources[{index}]").decode("utf-8").removesuffix("\n").removesuffix("\r")
        except UnicodeDecodeError:
            raise Invalid(name, "$", "文本资源必须使用 UTF-8") from None
        label(text, LIMITS["stringUnits"], name, "$")
        resources[name] = text

    pages = {}
    page_cards = set()
    if "pages" in manifest and api["min"] < 3:
        raise Invalid(MANIFEST, "$.pages", "插件页面要求 api.min 至少为 3", "INCOMPATIBLE")
    card_ids = {card["id"] for card in manifest["cards"]}
    for i, page in enumerate(manifest.get("pages", [])):
        path = f"$.pages[{i}]"
        key = page["id"]
        if key in pages:
            raise Invalid(MANIFEST, path + ".id", "页面 ID 重复")
        if len(manifest["id"] + "/page." + key) > 96:
            raise Invalid(MANIFEST, path + ".id", "工作区动作标识不能超过 96 个字符", "LIMIT")
        pages[key] = page
        for j, ref in enumerate(page["cards"]):
            if ref not in card_ids:
                raise Invalid(MANIFEST, f"{path}.cards[{j}]", "页面只能引用本包已有卡片", "REFERENCE")
            page_cards.add(ref)
    # A view shared by two cards can be used on a page through either ID.
    page_views = {c["view"] for c in manifest["cards"] if c["id"] in page_cards}

    referenced = set()
    used_capabilities = set()
    views = {}

    def walk(node, depth, path):
        nonlocal count, week_seen
        count += 1
        if count > LIMITS["nodes"] or depth > LIMITS["viewDepth"]:
            raise Invalid(file, path, "单棵视图超过 64 个节点或 16 层", "LIMIT")
        if node["type"] in ("ifSetting", "settingText"):
            field = fields.get(node["field"])
            if not field:
                raise Invalid(file, path + ".field", "必须引用本卡片的设置", "REFERENCE")
            used_fields.add(node["field"])
            if node["type"] == "ifSetting":
                if not valid_condition(field, node["equals"]):
                    raise Invalid(file, path + ".equals", "显示条件只能匹配开关或单选设置的有效值", "REFERENCE")
            elif field["type"] != "text":
                raise Invalid(file, path + ".field", "只有文本设置可以用作卡片文案", "REFERENCE")
        if node["type"] == "openPage":
            if api["min"] < 3:
                raise Invalid(file, path, "页面入口要求 api.min 至少为 3", "INCOMPATIBLE")
            if file in page_views:
                raise Invalid(file, path, "页面中的卡片不能包含插件页面入口", "REFERENCE")
            if node["page"] not in pages:
                raise Invalid(file, path + ".page", "只能打开本包已声明的页面", "REFERENCE")
        key = NODE_CAPABILITIES.get(node["type"])
        if key == EXAM_SUMMARY:
            if depth != 1:
                raise Invalid(file, path, "考试摘要只能作为卡片根节点")
            if fields:
                raise Invalid(MANIFEST, f"$.cards[{i}].settings", "考试摘要沿用宿主设置，不接受自定义设置")
            # Schema checks allowed values and non-empty lines. Enforce the cross-line permutation here.
            tokens = [field for line in node["details"] for field in line]
            expected = DEFS["ExamSummary"]["properties"]["details"]["items"]["items"]["enum"]
            if sorted(tokens) != sorted(expected):
                raise Invalid(file, path + ".details", "地点、座位、类型和总数须各出现一次")
        if key == WEEK:
            if week_seen:
                raise Invalid(file, path, "每张卡片最多包含一个本周课表组件（含隐藏分支）", "LIMIT")
            week_seen = True
        if key:
            if key not in dependencies:
                raise Invalid(file, path + ".type", f"组件需要声明 {key} 及对应权限", "DEPENDENCY")
            used_capabilities.add(key)
        if "resource" in node:
            name = node["resource"]
            if name not in resources:
                raise Invalid(file, path + ".resource", "文本资源未在清单中声明", "REFERENCE")
            referenced.add(name)
        for j, child in enumerate(node.get("children", [])):
            walk(child, depth + 1, f"{path}.children[{j}]")

    ids = set()
    for i, card in enumerate(manifest["cards"]):
        if card["id"] in ids:
            raise Invalid(MANIFEST, f"$.cards[{i}].id", "卡片 ID 重复")
        ids.add(card["id"])
        file = card["view"]
        if file not in views:
            node = document(required(file, f"$.cards[{i}].view"), file)
            validate(node, DEFS["View"], file)
            views[file] = node
        # A shared tree is checked against each card's own declaration and defaults.
        fields = settings_for(card, f"$.cards[{i}].settings", api["min"])
        used_fields = set()
        count = 0
        week_seen = False
        walk(views[file], 1, "$")
        if used_fields != fields.keys():
            raise Invalid(MANIFEST, f"$.cards[{i}].settings", "存在未使用的设置", "REFERENCE")
    extra = files.keys() - {MANIFEST} - resources.keys() - views.keys()
    if extra:
        raise Invalid(sorted(extra)[0], "$", "文件未在清单声明", "REFERENCE")
    if referenced != resources.keys():
        raise Invalid(MANIFEST, "$.resources", "存在未使用的资源", "REFERENCE")
    if used_capabilities != dependencies.keys():
        raise Invalid(MANIFEST, "$.permissions", "申请了未使用的权限", "DEPENDENCY")
    return manifest, views, resources
