"""Command-line interface for baysoz-tracebond.

Copyright (c) 2026 Baysöz Labs <baysozlabs@proton.me>. Licensed under MIT.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __email__, __version__
from .model import load_bundle
from .oracle import RULES, audit, load_baseline, sarif_report, scorecard

ATTRIBUTION = f"Baysöz Labs <{__email__}>"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tracebond",
        description=(
            "Offline OTLP trace structural-integrity oracle: orphan spans, broken links, "
            "traceparent conflicts, cycles and CI SARIF gates."
        ),
        epilog=f"Developed by {ATTRIBUTION}. Licensed under MIT. https://github.com/yazilimbaysoz-svg/baysoz-tracebond",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"tracebond {__version__} — {ATTRIBUTION}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser(
        "check",
        help="Audit OTLP/JSON trace exports and enforce structural-integrity gates.",
        epilog=f"By {ATTRIBUTION}. Zero network, zero agents, deterministic output.",
    )
    check.add_argument("paths", nargs="*", type=Path, help="OTLP/JSON span export files.")
    check.add_argument("--stdin", action="store_true", help="Read a single OTLP/JSON document from stdin.")
    check.add_argument("--format", choices=("text", "json", "sarif"), default="text", help="Output format.")
    check.add_argument("--output", type=Path, help="Write report to a file instead of stdout.")
    check.add_argument("--fail-on", choices=("error", "warning", "never"), default="error", help="Gate severity.")
    check.add_argument("--strict", action="store_true", help="Treat warnings as errors (alias for --fail-on warning).")
    check.add_argument("--baseline", type=Path, help="Suppress findings whose fingerprints appear in a SARIF baseline.")
    check.add_argument("--max-findings", type=int, default=0, help="Maximum findings to emit (0 = unlimited).")

    sub.add_parser("rules", help="List all deterministic integrity rules.", epilog=f"By {ATTRIBUTION}.")
    return parser


def _render_text(summary: dict[str, object], findings: list[object], attribution: str) -> str:
    lines = [
        f"baysoz-tracebond {__version__} — {attribution}",
        f"documents={summary['documents']} spans={summary['spans']} traces={summary['traces']} "
        f"links={summary['links']} errors={summary['errors']} warnings={summary['warnings']} "
        f"integrity_score={summary['integrity_score']}",
    ]
    if not findings:
        lines.append("PASS: zero structural integrity findings.")
        return "\n".join(lines)
    lines.append(f"findings={summary['findings']}:")
    for f in findings:
        lines.append(f"  [{f.severity.upper()}] {f.rule_id} {f.title} @ {f.location}")
        lines.append(f"      {f.message}")
        lines.append(f"      fix: {f.remediation}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "rules":
        lines = [f"baysoz-tracebond {__version__} rule catalog — {ATTRIBUTION}"]
        for rule_id, (severity, title, description) in sorted(RULES.items()):
            lines.append(f"{rule_id} [{severity}] {title}: {description}")
        print("\n".join(lines))
        return 0

    if args.stdin and args.paths:
        parser.error("--stdin cannot be combined with file paths")
    if not args.stdin and not args.paths:
        parser.error("provide at least one OTLP/JSON path or use --stdin")
    if args.max_findings < 0:
        parser.error("--max-findings must be >= 0")

    stdin_text = sys.stdin.read() if args.stdin else None
    bundle = load_bundle(list(args.paths), stdin_text=stdin_text)
    findings = audit(bundle)

    if args.baseline is not None:
        try:
            known = load_baseline(str(args.baseline))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"tracebond: invalid baseline: {exc}", file=sys.stderr)
            return 2
        findings = [f for f in findings if f.fingerprint not in known]

    if args.max_findings:
        findings = findings[: args.max_findings]

    summary = scorecard(bundle, findings)
    if args.format == "sarif":
        report = sarif_report(findings, __version__, ",".join(str(p) for p in args.paths) or "<stdin>")
        report["runs"][0]["properties"] = {"summary": summary, "attribution": ATTRIBUTION}
        text = json.dumps(report, indent=2, sort_keys=True)
    elif args.format == "json":
        text = json.dumps(
            {"attribution": ATTRIBUTION, "version": __version__, "summary": summary, "findings": [f.to_dict() for f in findings]},
            indent=2,
            sort_keys=True,
        )
    else:
        text = _render_text(summary, findings, ATTRIBUTION)

    if args.output is not None:
        try:
            args.output.write_text(text + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"tracebond: cannot write output: {exc}", file=sys.stderr)
            return 2
    else:
        print(text)

    fail_on = "warning" if args.strict else args.fail_on
    if fail_on == "never":
        return 0
    if fail_on == "error" and any(f.severity == "error" for f in findings):
        return 1
    if fail_on == "warning" and findings:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
