"""Deterministic OTLP trace structural-integrity rules.

Copyright (c) 2026 Baysöz Labs <baysozlabs@proton.me>. Licensed under MIT.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from dataclasses import asdict, dataclass
from typing import Any

from .model import SPAN_ID_RE, TRACE_ID_RE, TRACEPARENT_RE, Span, TraceBundle

STATUS_CODES = {"STATUS_CODE_UNSET", "STATUS_CODE_OK", "STATUS_CODE_ERROR", "UNSET", "OK", "ERROR"}
FLAG_SAMPLED = 1

RULES: dict[str, tuple[str, str, str]] = {
    "TB001": ("error", "invalid-trace-id", "traceId must be 32 lowercase hex characters."),
    "TB002": ("error", "invalid-span-id", "spanId must be 16 lowercase hex characters."),
    "TB003": ("error", "zero-identifier", "traceId and spanId must not be all-zero."),
    "TB004": ("error", "duplicate-span-id", "Each (traceId, spanId) pair must be unique in an export."),
    "TB005": ("error", "missing-parent", "parentSpanId must resolve to a span in the same trace export."),
    "TB006": ("error", "parent-cycle", "Parent references must not form a cycle."),
    "TB007": ("error", "self-parent", "A span must not be its own parent."),
    "TB008": ("error", "parent-cross-trace", "A parentSpanId must not resolve to a different traceId."),
    "TB009": ("error", "invalid-timestamps", "Span start/end must be positive and end >= start."),
    "TB010": ("warning", "broken-span-link", "Span link target must resolve to a known span."),
    "TB011": ("error", "invalid-link-id", "Span link traceId/spanId must be valid lowercase hex."),
    "TB012": ("error", "missing-root", "Each trace must contain at least one root span."),
    "TB013": ("warning", "multiple-roots", "A single trace should have exactly one root span."),
    "TB014": ("error", "traceparent-trace-mismatch", "W3C traceparent trace-id must equal span traceId."),
    "TB015": ("error", "traceparent-parent-mismatch", "W3C traceparent span-id must match local parentSpanId or a distinct remote parent."),
    "TB016": ("warning", "traceparent-flag-conflict", "W3C traceparent sampled bit must match OTLP flags bit 0."),
    "TB017": ("warning", "invalid-traceparent", "W3C traceparent attribute must be RFC 9110-style 4-field hex."),
    "TB018": ("error", "invalid-status-code", "OTLP status.code must be a defined StatusCode enum."),
    "TB019": ("warning", "error-status-no-message", "STATUS_CODE_ERROR should carry a status message."),
    "TB020": ("warning", "child-outside-parent", "Child span must be temporally contained within its parent."),
    "TB021": ("warning", "missing-service-name", "Resource must declare a non-empty service.name attribute."),
    "TB022": ("warning", "zero-duration-root", "Root span duration must be positive."),
    "TB023": ("error", "parse-error", "Input document must be well-formed OTLP/JSON."),
}


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    title: str
    message: str
    location: str
    trace_id: str
    span_id: str
    remediation: str
    fingerprint: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def _fingerprint(rule_id: str, location: str, trace_id: str, span_id: str, message: str) -> str:
    payload = "|".join((rule_id, location, trace_id, span_id, message))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _make(
    findings: list[Finding],
    rule_id: str,
    message: str,
    span: Span | None = None,
    location: str | None = None,
    remediation: str = "Inspect the exporter, propagator, or collector pipeline for this trace.",
) -> None:
    severity, title, _ = RULES[rule_id]
    trace_id = span.trace_id if span else ""
    span_id = span.span_id if span else ""
    where = location or (span.location if span else "<document>")
    findings.append(
        Finding(
            rule_id=rule_id,
            severity=severity,
            title=title,
            message=message,
            location=where,
            trace_id=trace_id,
            span_id=span_id,
            remediation=remediation,
            fingerprint=_fingerprint(rule_id, where, trace_id, span_id, message),
        )
    )


def _traceparent_attribute(span: Span) -> str | None:
    for key in ("traceparent", "http.request.header.traceparent", "messaging.traceparent"):
        value = span.attributes.get(key)
        if isinstance(value, str):
            return value.strip()
    return None


def audit(bundle: TraceBundle) -> list[Finding]:
    """Run all deterministic structural-integrity rules over a trace bundle."""
    findings: list[Finding] = []

    parse_errors = list(bundle.parse_errors)
    parse_errors.extend(error for doc in bundle.documents for error in doc.parse_errors)
    for location, message in parse_errors:
        _make(findings, "TB023", message, location=location, remediation="Fix malformed JSON or OTLP structure.")

    spans = bundle.spans
    by_key: dict[tuple[str, str], list[Span]] = defaultdict(list)
    by_span_id: dict[str, list[Span]] = defaultdict(list)
    by_trace: dict[str, list[Span]] = defaultdict(list)

    for span in spans:
        by_key[(span.trace_id, span.span_id)].append(span)
        by_span_id[span.span_id].append(span)
        by_trace[span.trace_id].append(span)

        if not TRACE_ID_RE.match(span.trace_id):
            _make(findings, "TB001", f"Invalid traceId {span.trace_id!r}.", span, remediation="Emit lowercase 32-hex traceId.")
        if not SPAN_ID_RE.match(span.span_id):
            _make(findings, "TB002", f"Invalid spanId {span.span_id!r}.", span, remediation="Emit lowercase 16-hex spanId.")
        zero_trace = bool(TRACE_ID_RE.match(span.trace_id)) and not int(span.trace_id, 16)
        zero_span = bool(SPAN_ID_RE.match(span.span_id)) and not int(span.span_id, 16)
        if zero_trace or zero_span:
            _make(findings, "TB003", "Zero-valued traceId or spanId is reserved and invalid.", span)

        if span.start_time_unix_nano <= 0 or span.end_time_unix_nano <= 0 or span.end_time_unix_nano < span.start_time_unix_nano:
            _make(
                findings,
                "TB009",
                f"Invalid interval start={span.start_time_unix_nano} end={span.end_time_unix_nano}.",
                span,
                remediation="Ensure monotonic, positive Unix nanosecond timestamps.",
            )

        code = span.status.get("code")
        if code is not None and code not in STATUS_CODES:
            _make(findings, "TB018", f"Unknown status.code {code!r}.", span)
        if code in ("STATUS_CODE_ERROR", "ERROR") and not str(span.status.get("message") or "").strip():
            _make(findings, "TB019", "Error status has no explanatory message.", span)

        if not str(span.resource_attributes.get("service.name") or "").strip():
            _make(
                findings,
                "TB021",
                "Resource is missing service.name.",
                span,
                remediation="Set resource attribute service.name on the SDK or Collector resource processor.",
            )

        tp = _traceparent_attribute(span)
        if tp is not None:
            match = TRACEPARENT_RE.match(tp)
            if match is None:
                _make(findings, "TB017", f"Malformed W3C traceparent {tp!r}.", span)
            else:
                if match.group("trace_id") != span.trace_id:
                    _make(
                        findings,
                        "TB014",
                        f"traceparent trace-id {match.group('trace_id')} != span traceId {span.trace_id}.",
                        span,
                    )
                tp_parent = match.group("span_id")
                if span.parent_span_id:
                    if tp_parent != span.parent_span_id:
                        _make(
                            findings,
                            "TB015",
                            f"traceparent span-id {tp_parent} != span parentSpanId {span.parent_span_id}.",
                            span,
                        )
                elif tp_parent == span.span_id or not int(tp_parent, 16):
                    _make(
                        findings,
                        "TB015",
                        f"Root span traceparent span-id {tp_parent} must be a distinct nonzero remote parent.",
                        span,
                    )
                tp_sampled = int(match.group("flags"), 16) & 1
                otlp_sampled = span.flags & 1
                if tp_sampled != otlp_sampled:
                    _make(
                        findings,
                        "TB016",
                        f"traceparent sampled={tp_sampled} conflicts with OTLP flags sampled={otlp_sampled}.",
                        span,
                    )

        for link in span.links:
            if not TRACE_ID_RE.match(link.trace_id) or not SPAN_ID_RE.match(link.span_id):
                _make(
                    findings,
                    "TB011",
                    f"Invalid link target traceId={link.trace_id!r} spanId={link.span_id!r}.",
                    span,
                )
            elif (link.trace_id, link.span_id) not in by_key:
                _make(
                    findings,
                    "TB010",
                    f"Link target {link.trace_id}/{link.span_id} not present in export.",
                    span,
                    remediation="Export linked spans together or ingest their traces before enforcing link integrity.",
                )

    for key, occurrences in by_key.items():
        if len(occurrences) > 1:
            for span in occurrences[1:]:
                _make(
                    findings,
                    "TB004",
                    f"Duplicate span identity {key[0]}/{key[1]} also seen at {occurrences[0].location}.",
                    span,
                    remediation="Deduplicate spans in the collector or fix retry/requeue logic in the exporter.",
                )

    for trace_id, trace_spans in by_trace.items():
        present_ids = {s.span_id for s in trace_spans}
        roots = [s for s in trace_spans if not s.parent_span_id]
        if not roots and trace_spans:
            _make(
                findings,
                "TB012",
                f"Trace {trace_id} has {len(trace_spans)} spans but no root.",
                trace_spans[0],
                remediation="Capture root spans or reconstruct missing parents from upstream services.",
            )
        elif len(roots) > 1:
            _make(
                findings,
                "TB013",
                f"Trace {trace_id} has {len(roots)} root spans.",
                roots[1],
                remediation="Check context propagation and trace-id generation across entry points.",
            )
        for root in roots:
            if root.end_time_unix_nano - root.start_time_unix_nano == 0 and root.start_time_unix_nano > 0:
                _make(findings, "TB022", "Root span has zero duration.", root)

        for span in trace_spans:
            parent = span.parent_span_id
            if not parent:
                continue
            if parent == span.span_id:
                _make(findings, "TB007", "Span is its own parent.", span)
                continue
            if parent not in present_ids:
                if parent in by_span_id:
                    _make(
                        findings,
                        "TB008",
                        f"parentSpanId {parent} resolves to a different trace.",
                        span,
                        remediation="Fix context propagation that reused a span-id across trace-ids.",
                    )
                else:
                    _make(
                        findings,
                        "TB005",
                        f"Orphan span: parentSpanId {parent} is absent from trace {trace_id}.",
                        span,
                        remediation="Ensure the parent span is exported or fix broken context propagation at the service boundary.",
                    )
                continue
            parent_span = by_key[(trace_id, parent)][0]
            if (
                parent_span.start_time_unix_nano > 0
                and span.start_time_unix_nano > 0
                and (
                    span.start_time_unix_nano < parent_span.start_time_unix_nano
                    or span.end_time_unix_nano > parent_span.end_time_unix_nano
                )
            ):
                _make(
                    findings,
                    "TB020",
                    f"Child interval [{span.start_time_unix_nano},{span.end_time_unix_nano}] escapes parent "
                    f"[{parent_span.start_time_unix_nano},{parent_span.end_time_unix_nano}].",
                    span,
                    remediation="Check NTP/clock synchronization or timestamp assignment in instrumentation.",
                )

            seen: set[str] = {span.span_id}
            cursor = parent
            while cursor and cursor in present_ids:
                if cursor in seen:
                    _make(findings, "TB006", f"Parent cycle detected at span {cursor}.", span)
                    break
                seen.add(cursor)
                parent_candidates = by_key.get((trace_id, cursor))
                cursor = parent_candidates[0].parent_span_id if parent_candidates else ""

    findings.sort(key=lambda f: (f.rule_id, f.location, f.trace_id, f.span_id, f.fingerprint))
    return findings


def scorecard(bundle: TraceBundle, findings: list[Finding]) -> dict[str, Any]:
    spans = bundle.spans
    traces: set[str] = {s.trace_id for s in spans}
    return {
        "documents": len(bundle.documents),
        "spans": len(spans),
        "traces": len(traces),
        "links": sum(len(s.links) for s in spans),
        "findings": len(findings),
        "errors": sum(1 for f in findings if f.severity == "error"),
        "warnings": sum(1 for f in findings if f.severity == "warning"),
        "rules_triggered": sorted({f.rule_id for f in findings}),
        "integrity_score": round(
            max(
                0.0,
                100.0
                - 10.0 * sum(1 for f in findings if f.severity == "error")
                - 2.0 * sum(1 for f in findings if f.severity == "warning"),
            ),
            2,
        ),
    }


def sarif_report(findings: list[Finding], tool_version: str, source: str) -> dict[str, Any]:
    rules = [
        {
            "id": rule_id,
            "shortDescription": {"text": title},
            "fullDescription": {"text": description},
            "defaultConfiguration": {"level": severity},
            "properties": {"tags": ["security", "observability", "opentelemetry"]},
        }
        for rule_id, (severity, title, description) in sorted(RULES.items())
    ]
    results = [
        {
            "ruleId": f.rule_id,
            "level": "error" if f.severity == "error" else "warning",
            "message": {"text": f.message},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": source},
                        "region": {"startLine": 1},
                    },
                    "logicalLocations": [
                        {"name": f"trace/{f.trace_id}/span/{f.span_id}" if f.span_id else f.location},
                    ],
                }
            ],
            "partialFingerprints": {"tracebond/v1": f.fingerprint},
            "properties": {
                "traceId": f.trace_id,
                "spanId": f.span_id,
                "location": f.location,
                "remediation": f.remediation,
                "attribution": "Baysöz Labs <baysozlabs@proton.me>",
            },
        }
        for f in findings
    ]
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "baysoz-tracebond",
                        "version": tool_version,
                        "informationUri": "https://github.com/yazilimbaysoz-svg/baysoz-tracebond",
                        "organization": "Baysöz Labs",
                        "contactEmail": "baysozlabs@proton.me",
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }


def load_baseline(path: str) -> set[str]:
    """Read fingerprints from an existing SARIF report for baseline suppression."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    fingerprints: set[str] = set()
    for run in data.get("runs", []):
        for result in run.get("results", []):
            value = result.get("partialFingerprints", {}).get("tracebond/v1")
            if isinstance(value, str):
                fingerprints.add(value)
    return fingerprints
