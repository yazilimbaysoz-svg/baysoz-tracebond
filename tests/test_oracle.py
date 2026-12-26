"""Deterministic rule verification for baysoz-tracebond.

Copyright (c) 2026 Baysöz Labs <baysozlabs@proton.me>. Licensed under MIT.
"""

from __future__ import annotations

import json

from baysoz_tracebond.model import TraceBundle, load_document
from baysoz_tracebond.oracle import RULES, audit, sarif_report, scorecard

from .conftest import CHILD, LINKED, ROOT, TRACE_A, TRACE_B, otlp_document, raw_span


def rules(bundle: TraceBundle) -> set[str]:
    return {f.rule_id for f in audit(bundle)}


def bundle_of(doc: dict) -> TraceBundle:
    return TraceBundle(documents=[load_document("input.json", json.dumps(doc))])


def test_clean_trace_has_zero_findings(clean_document):
    bundle = bundle_of(clean_document)
    assert audit(bundle) == []
    assert scorecard(bundle, [])["integrity_score"] == 100.0


def test_invalid_trace_and_span_ids():
    doc = otlp_document(raw_span("ZZ", trace_id="short"))
    assert {"TB001", "TB002"} <= rules(bundle_of(doc))


def test_zero_identifier():
    doc = otlp_document(raw_span("0" * 16, trace_id="0" * 32))
    assert "TB003" in rules(bundle_of(doc))


def test_duplicate_span_id():
    doc = otlp_document(raw_span(ROOT), raw_span(ROOT))
    assert "TB004" in rules(bundle_of(doc))


def test_orphan_missing_parent_and_no_root():
    doc = otlp_document(raw_span(CHILD, parent=ROOT))
    assert {"TB005", "TB012"} <= rules(bundle_of(doc))


def test_multiple_roots():
    doc = otlp_document(raw_span(ROOT), raw_span(CHILD))
    assert "TB013" in rules(bundle_of(doc))


def test_self_parent_and_cycle():
    doc = otlp_document(raw_span(ROOT, parent=ROOT))
    assert "TB007" in rules(bundle_of(doc))
    cycle = otlp_document(
        raw_span(ROOT, parent=CHILD),
        raw_span(CHILD, parent=ROOT, start=50, end=100),
    )
    assert "TB006" in rules(bundle_of(cycle))


def test_parent_cross_trace():
    doc = otlp_document(raw_span(ROOT, trace_id=TRACE_A), raw_span(CHILD, trace_id=TRACE_B, parent=ROOT))
    assert "TB008" in rules(bundle_of(doc))


def test_invalid_timestamps():
    doc = otlp_document(raw_span(ROOT, start=500, end=100))
    assert "TB009" in rules(bundle_of(doc))


def test_broken_and_valid_links():
    broken = otlp_document(
        raw_span(ROOT),
        raw_span(CHILD, parent=ROOT, links=[{"traceId": TRACE_B, "spanId": LINKED}]),
    )
    assert "TB010" in rules(bundle_of(broken))
    good = otlp_document(
        raw_span(ROOT),
        raw_span(LINKED),
        raw_span(CHILD, parent=ROOT, links=[{"traceId": TRACE_A, "spanId": LINKED}]),
    )
    assert "TB010" not in rules(bundle_of(good))


def test_invalid_link_id():
    doc = otlp_document(raw_span(ROOT, links=[{"traceId": "bad", "spanId": "bad"}]))
    assert "TB011" in rules(bundle_of(doc))


def test_traceparent_agreement_and_mismatches():
    remote = "5" * 16
    good = otlp_document(
        raw_span(ROOT, attributes=[{"key": "traceparent", "value": {"stringValue": f"00-{TRACE_A}-{remote}-01"}}]),
        raw_span(CHILD, parent=ROOT, attributes=[{"key": "traceparent", "value": {"stringValue": f"00-{TRACE_A}-{ROOT}-01"}}]),
    )
    assert not ({"TB014", "TB015", "TB016", "TB017"} & rules(bundle_of(good)))

    bad = otlp_document(
        raw_span(ROOT, attributes=[{"key": "traceparent", "value": {"stringValue": f"00-{TRACE_B}-{remote}-01"}}]),
        raw_span(
            CHILD,
            parent=ROOT,
            flags=0,
            attributes=[{"key": "traceparent", "value": {"stringValue": f"00-{TRACE_A}-{remote}-01"}}],
        ),
    )
    assert {"TB014", "TB015", "TB016"} <= rules(bundle_of(bad))

    self_parent = otlp_document(
        raw_span(ROOT, attributes=[{"key": "traceparent", "value": {"stringValue": f"00-{TRACE_A}-{ROOT}-01"}}])
    )
    assert "TB015" in rules(bundle_of(self_parent))

    malformed = otlp_document(
        raw_span(ROOT, attributes=[{"key": "traceparent", "value": {"stringValue": "00-not-valid"}}])
    )
    assert "TB017" in rules(bundle_of(malformed))


def test_status_and_service_name_rules():
    doc = otlp_document(
        raw_span(ROOT, status={"code": "BOGUS"}),
        raw_span(CHILD, parent=ROOT, status={"code": "STATUS_CODE_ERROR"}),
        service="",
    )
    assert {"TB018", "TB019", "TB021"} <= rules(bundle_of(doc))


def test_child_outside_parent_and_zero_duration_root():
    doc = otlp_document(
        raw_span(ROOT, start=100, end=100),
        raw_span(CHILD, parent=ROOT, start=50, end=900),
    )
    assert {"TB020", "TB022"} <= rules(bundle_of(doc))


def test_parse_error_rule():
    bundle = TraceBundle(documents=[load_document("broken.json", "{not json")])
    assert "TB023" in rules(bundle)


def test_sarif_schema_and_attribution():
    findings = audit(bundle_of(otlp_document(raw_span(CHILD, parent=ROOT))))
    report = sarif_report(findings, "0.1.0", "input.json")
    assert report["version"] == "2.1.0"
    assert report["runs"][0]["tool"]["driver"]["organization"] == "Baysöz Labs"
    assert report["runs"][0]["tool"]["driver"]["contactEmail"] == "baysozlabs@proton.me"
    assert len(report["runs"][0]["results"]) == len(findings)
    assert all(rule in {r["id"] for r in report["runs"][0]["tool"]["driver"]["rules"]} for rule in RULES)
