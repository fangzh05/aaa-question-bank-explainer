"""Deterministic final QA gate for AAA题库解析大师 outputs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import provider_runtime as rt


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--input", required=True)
    parser.add_argument("--expected-qid", action="append", default=[])
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    root = Path(args.project_root)
    text = Path(args.input).read_text(encoding="utf-8")
    report = rt.run_final_qa(root, text, expected_qids=args.expected_qid or None)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
