"""CLI gate and output-contract verification for baysoz-tracebond.

Copyright (c) 2026 Baysöz Labs <baysozlabs@proton.me>. Licensed under MIT.
"""

from __future__ import annotations

import json
import subprocess
import sys

from .conftest import CHILD, ROOT, otlp_document, raw_span


def run_cli(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "baysoz_tracebond.cli", *args],
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


def test_version_and_help_attribute_baysöz_labs():
    version = run_cli("--version")
    assert version.returncode == 0
    assert "Baysöz Labs" in version.stdout
    assert "baysozlabs@proton.me" in version.stdout
    help_out = run_cli("--help")
    assert help_out.returncode == 0
    assert "Baysöz Labs" in help_out.stdout
    assert "baysozlabs@proton.me" in help_out.stdout


def test_rules_command():
    res = run_cli("rules")
    assert res.returncode == 0
    assert "TB001" in res.stdout
    assert "Baysöz Labs" in res.stdout


def test_stdin_clean_pass_text():
    doc = json.dumps(otlp_document(raw_span(ROOT), raw_span(CHILD, parent=ROOT)))
    res = run_cli("check", "--stdin", stdin=doc)
    assert res.returncode == 0
    assert "PASS" in res.stdout
    assert "Baysöz Labs" in res.stdout


def test_stdin_error_gate_and_json(tmp_path):
    doc = json.dumps(otlp_document(raw_span(CHILD, parent=ROOT)))
    res = run_cli("check", "--stdin", "--format", "json", stdin=doc)
    assert res.returncode == 1
    payload = json.loads(res.stdout)
    assert payload["summary"]["errors"] >= 2
    assert "TB005" in payload["summary"]["rules_triggered"]
    assert payload["attribution"].startswith("Baysöz Labs")

    out = tmp_path / "report.sarif"
    res2 = run_cli("check", "--stdin", "--format", "sarif", "--output", str(out), stdin=doc)
    assert res2.returncode == 1
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["version"] == "2.1.0"
    assert report["runs"][0]["results"]


def test_baseline_suppression_and_max_findings(tmp_path):
    doc = json.dumps(otlp_document(raw_span(CHILD, parent=ROOT)))
    baseline = tmp_path / "baseline.sarif"
    res = run_cli("check", "--stdin", "--format", "sarif", "--output", str(baseline), stdin=doc)
    assert res.returncode == 1
    suppressed = run_cli("check", "--stdin", "--baseline", str(baseline), stdin=doc)
    assert suppressed.returncode == 0
    assert "PASS" in suppressed.stdout

    capped = run_cli("check", "--stdin", "--format", "json", "--max-findings", "1", stdin=doc)
    assert len(json.loads(capped.stdout)["findings"]) == 1


def test_never_fail_and_strict(tmp_path):
    doc = json.dumps(otlp_document(raw_span(ROOT), raw_span(CHILD, parent=ROOT, status={"code": "STATUS_CODE_ERROR"})))
    path = tmp_path / "warn.json"
    path.write_text(doc, encoding="utf-8")
    assert run_cli("check", str(path)).returncode == 0
    assert run_cli("check", str(path), "--strict").returncode == 1
    assert run_cli("check", str(path), "--fail-on", "never").returncode == 0


def test_invalid_input_and_arguments(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{bad", encoding="utf-8")
    res = run_cli("check", str(bad), "--format", "json")
    assert res.returncode == 1
    assert "TB023" in json.loads(res.stdout)["summary"]["rules_triggered"]
    assert run_cli("check").returncode == 2
    assert run_cli("check", "--stdin", str(bad), stdin="{}").returncode == 2
