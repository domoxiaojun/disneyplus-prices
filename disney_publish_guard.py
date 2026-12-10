"""Compare the candidate feed to the checked-in, previously published feed."""
import argparse
import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path

MIN_RETENTION_PERCENT = 90
MARKET_CODE = re.compile(r"[A-Z]{2}")
CNY_PRICE = re.compile(r"CNY ([0-9]+(?:\.[0-9]+)?)")


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def positive_cny(value):
    match = CNY_PRICE.fullmatch(value) if isinstance(value, str) else None
    return match is not None and Decimal(match[1]) > 0


def market_codes(path, stage):
    if not path.is_file():
        return set()
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("JSON 顶层应为对象")

    result = set()
    for code, entry in payload.items():
        if not MARKET_CODE.fullmatch(code):
            continue
        if stage == "raw":
            if isinstance(entry, list) and any(
                isinstance(row, dict) and nonblank(row.get("plan")) and nonblank(row.get("price"))
                for row in entry
            ):
                result.add(code)
        elif isinstance(entry, dict) and isinstance(entry.get("plans"), list) and any(
            isinstance(row, dict)
            and nonblank(row.get("plan_name"))
            and any(positive_cny(row.get(f"{period}_price_cny")) for period in ("monthly", "annual"))
            for row in entry["plans"]
        ):
            result.add(code)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["raw", "processed"])
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()

    stage = {"raw": "采集", "processed": "换算"}[args.stage]
    lines = [f"### Disney+ 市场覆盖检查：{stage}"]
    try:
        previous = market_codes(args.baseline, args.stage)
        current = market_codes(args.candidate, args.stage)
    except (ValueError, OSError):
        lines.append("无法读取有效的 JSON 快照。")
        passed = False
    else:
        retained = previous & current
        missing = previous - current
        added = current - previous
        passed = bool(previous and current) and len(retained) * 100 >= len(previous) * MIN_RETENTION_PERCENT
        lines.extend([
            f"上一版 {len(previous)} 个，本次 {len(current)} 个，保留 {len(retained)}/{len(previous)} 个"
            f"（要求至少 {MIN_RETENTION_PERCENT}%）；新增市场不抵扣缺失市场。",
            f"缺失市场：{', '.join(sorted(missing)) or '无'}",
            f"新增市场：{', '.join(sorted(added)) or '无'}",
        ])
        if not previous:
            lines.append("上一版无有效市场，无法建立发布基线。")
    lines.append("✅ 覆盖检查通过。" if passed else "❌ 已阻止发布，保留上一版。")
    report = "\n\n".join(lines) + "\n"
    print(report)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as stream:
            stream.write(report + "\n")

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
