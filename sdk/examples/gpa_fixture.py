"""Offline synthetic example only. API 1 never runs this file or reads real grades."""

import json
from decimal import Decimal, ROUND_HALF_UP

# Synthetic term projections, already deduplicated and graded by the hypothetical host.
# (eligible, credits, projected points). No school-specific score conversion here.
ROWS = [
    (True, "3", "3.9"),
    (True, "2", "3.4"),
    (True, None, "4.5"),
    (False, "6", "4.5"),
    (True, "0", "2.3"),
    (True, "1", None),
]


def summary(rows):
    courses = [(Decimal(credits), Decimal(points)) for eligible, credits, points in rows
               if eligible and credits and points is not None and Decimal(credits) > 0]
    if not courses:
        return "GPA —", "暂无可计入的课程"
    total = sum(weight for weight, _ in courses)
    weighted = sum(weight * value for weight, value in courses)
    average = (weighted / total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"GPA {average}", f"计入 {len(courses)} 门 · {total.normalize():f} 学分"


def view():
    title, detail = summary(ROWS)
    return {"type": "list", "children": [
        {"type": "title", "text": title},
        {"type": "text", "text": detail},
        {"type": "status", "text": "合成样例 · 未读取个人成绩"},
    ]}


if __name__ == "__main__":
    print(json.dumps(view(), ensure_ascii=False, indent=2))
