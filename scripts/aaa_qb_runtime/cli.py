"""CLI contract shared by the compatibility entry point."""

from __future__ import annotations

import argparse
import warnings


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--input")
    parser.add_argument("--batch-id", default="batch")
    parser.add_argument("--stream", dest="stream", action="store_true", default=False)
    parser.add_argument("--no-stream", dest="stream", action="store_false")
    parser.add_argument("--resume", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--batch-size", default="auto")
    parser.add_argument("--micro-batch-size", type=int, default=10)
    parser.add_argument("--exam-mode", action="store_true")
    parser.add_argument("--abort-file", default="logs/abort.flag")
    parser.add_argument("--cleanup", dest="cleanup", action="store_true", default=True)
    parser.add_argument("--no-cleanup", dest="cleanup", action="store_false")
    parser.add_argument("--keep-partial-after-success", action="store_true")
    parser.add_argument("--max-failed-partials", type=int, default=5)
    parser.add_argument("--max-replaced-batches", type=int, default=3)
    parser.add_argument("--max-archived-logs", type=int, default=10)
    parser.add_argument("--resume-all", action="store_true")
    return parser


def note_legacy_resume_flag(enabled: bool) -> None:
    if enabled:
        warnings.warn("--resume is deprecated: ledger pipelines resume automatically", DeprecationWarning, stacklevel=2)
