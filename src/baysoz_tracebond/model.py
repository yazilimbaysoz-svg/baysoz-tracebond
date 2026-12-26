"""OTLP trace JSON document model and normalization.

Copyright (c) 2026 Baysöz Labs <baysozlabs@proton.me>. Licensed under MIT.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TRACE_ID_RE = re.compile(r"^[0-9a-f]{32}$")
SPAN_ID_RE = re.compile(r"^[0-9a-f]{16}$")
TRACEPARENT_RE = re.compile(
    r"^(?P<version>[0-9a-f]{2})-(?P<trace_id>[0-9a-f]{32})-(?P<span_id>[0-9a-f]{16})-(?P<flags>[0-9a-f]{2})$"
)


class InputError(ValueError):
    """Raised when an input document cannot be interpreted as OTLP trace JSON."""


@dataclass(frozen=True)
class SpanLink:
    trace_id: str
    span_id: str
    attributes: dict[str, Any]
    raw: dict[str, Any]


@dataclass(frozen=True)
class Span:
    index: int
    trace_id: str
    span_id: str
    parent_span_id: str
    name: str
    kind: int
    start_time_unix_nano: int
    end_time_unix_nano: int
    attributes: dict[str, Any]
    status: dict[str, Any]
    flags: int
    links: tuple[SpanLink, ...]
    resource_attributes: dict[str, Any]
    scope_name: str
    location: str


@dataclass(frozen=True)
class Document:
    path: str
    spans: tuple[Span, ...]
    parse_errors: tuple[tuple[str, str], ...] = ()


@dataclass
class TraceBundle:
    documents: list[Document] = field(default_factory=list)
    parse_errors: list[tuple[str, str]] = field(default_factory=list)

    @property
    def spans(self) -> list[Span]:
        return [span for doc in self.documents for span in doc.spans]


def _as_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 10)
        except ValueError:
            return default
    return default


def _attribute_map(entries: Any) -> dict[str, Any]:
    if not isinstance(entries, list):
        return {}
    result: dict[str, Any] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        key = entry.get("key")
        if not isinstance(key, str):
            continue
        value = entry.get("value", entry)
        if not isinstance(value, dict):
            result[key] = value
            continue
        for value_key in ("stringValue", "intValue", "boolValue", "doubleValue", "bytesValue"):
            if value_key in value:
                result[key] = value[value_key]
                break
        else:
            array = value.get("arrayValue")
            if isinstance(array, dict):
                result[key] = array.get("values", [])
            else:
                kv = value.get("kvlistValue")
                result[key] = kv.get("values", []) if isinstance(kv, dict) else None
    return result


def _string(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _normalize_span(
    raw: dict[str, Any],
    index: int,
    resource_attributes: dict[str, Any],
    scope_name: str,
    location: str,
) -> Span:
    links: list[SpanLink] = []
    raw_links = raw.get("links")
    if isinstance(raw_links, list):
        for link in raw_links:
            if isinstance(link, dict):
                links.append(
                    SpanLink(
                        trace_id=_string(link.get("traceId")),
                        span_id=_string(link.get("spanId")),
                        attributes=_attribute_map(link.get("attributes")),
                        raw=link,
                    )
                )
    status = raw.get("status") if isinstance(raw.get("status"), dict) else {}
    return Span(
        index=index,
        trace_id=_string(raw.get("traceId")),
        span_id=_string(raw.get("spanId")),
        parent_span_id=_string(raw.get("parentSpanId")),
        name=_string(raw.get("name")),
        kind=_as_int(raw.get("kind")),
        start_time_unix_nano=_as_int(raw.get("startTimeUnixNano")),
        end_time_unix_nano=_as_int(raw.get("endTimeUnixNano")),
        attributes=_attribute_map(raw.get("attributes")),
        status=status,
        flags=_as_int(raw.get("flags")),
        links=tuple(links),
        resource_attributes=resource_attributes,
        scope_name=scope_name,
        location=location,
    )


def _extract_spans(data: Any, location: str, errors: list[tuple[str, str]]) -> list[Span]:
    spans: list[Span] = []
    if isinstance(data, list):
        for item in data:
            spans.extend(_extract_spans(item, location, errors))
        return spans
    if not isinstance(data, dict):
        errors.append((location, "document root must be a JSON object or array"))
        return spans

    if "resourceSpans" in data:
        resource_spans = data["resourceSpans"]
        if not isinstance(resource_spans, list):
            errors.append((location, "resourceSpans must be an array"))
            return spans
        for rs_index, rs in enumerate(resource_spans):
            if not isinstance(rs, dict):
                errors.append((f"{location}#resourceSpans[{rs_index}]", "entry must be an object"))
                continue
            resource = rs.get("resource") if isinstance(rs.get("resource"), dict) else {}
            res_attrs = _attribute_map(resource.get("attributes"))
            scope_spans = rs.get("scopeSpans", [])
            if not isinstance(scope_spans, list):
                errors.append((f"{location}#resourceSpans[{rs_index}]", "scopeSpans must be an array"))
                continue
            for ss_index, ss in enumerate(scope_spans):
                if not isinstance(ss, dict):
                    errors.append((f"{location}#scopeSpans[{ss_index}]", "entry must be an object"))
                    continue
                scope = ss.get("scope") if isinstance(ss.get("scope"), dict) else {}
                scope_name = _string(scope.get("name"))
                entries = ss.get("spans", [])
                if not isinstance(entries, list):
                    errors.append((f"{location}#scopeSpans[{ss_index}]", "spans must be an array"))
                    continue
                for span_index, raw in enumerate(entries):
                    if not isinstance(raw, dict):
                        errors.append((f"{location}#span[{span_index}]", "span must be an object"))
                        continue
                    where = f"{location}#spans[{len(spans)}]"
                    spans.append(_normalize_span(raw, len(spans), res_attrs, scope_name, where))
        return spans

    if "spans" in data and isinstance(data["spans"], list):
        for span_index, raw in enumerate(data["spans"]):
            if isinstance(raw, dict):
                spans.append(_normalize_span(raw, len(spans), {}, "", f"{location}#spans[{span_index}]"))
            else:
                errors.append((f"{location}#spans[{span_index}]", "span must be an object"))
        return spans

    if {"traceId", "spanId"} & set(data):
        return [_normalize_span(data, 0, {}, "", location)]

    errors.append((location, "unrecognized OTLP/JSON structure"))
    return spans


def load_document(path: Path | str, raw_text: str | None = None) -> Document:
    """Parse an OTLP/JSON span document from disk or raw text."""
    name = str(path)
    errors: list[tuple[str, str]] = []
    try:
        text = raw_text if raw_text is not None else Path(path).read_text(encoding="utf-8")
        data = json.loads(text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors.append((name, f"invalid JSON input: {exc}"))
        return Document(path=name, spans=(), parse_errors=tuple(errors))
    return Document(path=name, spans=tuple(_extract_spans(data, name, errors)), parse_errors=tuple(errors))


def load_bundle(paths: list[Path | str], stdin_text: str | None = None) -> TraceBundle:
    """Load one or more OTLP/JSON documents."""
    bundle = TraceBundle()
    if stdin_text is not None:
        doc = load_document("<stdin>", stdin_text)
        bundle.documents.append(doc)
        bundle.parse_errors.extend(doc.parse_errors)
        return bundle
    for path in paths:
        doc = load_document(path)
        bundle.documents.append(doc)
        bundle.parse_errors.extend(doc.parse_errors)
    return bundle
