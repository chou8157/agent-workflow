"""用户视角验证发布门槛检查。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from experiments.frontier import validation_contract


DEFAULT_INPUT = Path(__file__).resolve().parent / "fixtures/validation/release_gate.json"


def load_gate_input(path=DEFAULT_INPUT):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("发布门槛输入必须是对象")
    return value


def evaluate_input(value, *, evidence_dir=None, report_path=None, report_sha256=None):
    fields = {"expected_failures", "skip_items", "journeys", "journey_pairs", "explorations", "uncovered_scope"}
    if not isinstance(value, dict) or set(value) - fields:
        return {"ready": False, "reasons": ["门槛只接受验收记录，不能自报测试结果或替换场景目录"]}
    if any(not isinstance(items, list) for items in value.values()):
        return {"ready": False, "reasons": ["门槛输入各字段必须为数组"]}
    return validation_contract.evaluate_release_gate(
        validation_contract.load_scenarios(), evidence_dir=evidence_dir,
        report_path=report_path, report_sha256=report_sha256, **value)


def main(argv=None):
    parser = argparse.ArgumentParser(description="检查用户视角验证的发布前缺口")
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="脱敏门槛输入 JSON")
    parser.add_argument("--report", help="本次 pytest 验证报告")
    parser.add_argument("--report-sha256", help="从可信运行端单独取得的本次报告摘要")
    args = parser.parse_args(argv)
    try:
        report = evaluate_input(load_gate_input(args.input), evidence_dir=Path(args.input).parent,
                                report_path=args.report, report_sha256=args.report_sha256)
    except (OSError, ValueError) as exc:
        report = {"ready": False, "reasons": ["无法读取门槛材料：" + str(exc)]}
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
