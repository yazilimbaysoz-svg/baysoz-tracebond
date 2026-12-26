"""Shared fixtures for baysoz-tracebond tests.

Copyright (c) 2026 Baysöz Labs <baysozlabs@proton.me>. Licensed under MIT.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from baysoz_tracebond.model import load_document

TRACE_A = "a" * 32
TRACE_B = "b" * 32
ROOT = "1" * 16
CHILD = "2" * 16
GRANDCHILD = "3" * 16
LINKED = "4" * 16


def raw_span(
    span_id: str,
    trace_id: str = TRACE_A,
    parent: str = "",
    start: int = 1_000_000,
    end: int = 2_000_000,
    name: str = "op",
    attributes: list[dict[str, Any]] | None = None,
    status: dict[str, str] | None = None,
    flags: int = 1,
    links: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    attrs = [{"key": "service.name", "value": {"stringValue": "api"}}]
    if attributes:
        attrs.extend(attributes)
    span: dict[str, Any] = {
        "traceId": trace_id,
        "spanId": span_id,
        "parentSpanId": parent,
        "name": name,
        "kind": 3,
        "startTimeUnixNano": str(start),
        "endTimeUnixNano": str(end),
        "attributes": attrs,
        "status": status or {"code": "STATUS_CODE_OK"},
        "flags": flags,
    }
    if links is not None:
        span["links"] = links
    return span


def otlp_document(*spans: dict[str, Any], service: str = "api") -> dict[str, Any]:
    attrs = [{"key": "service.name", "value": {"stringValue": service}}] if service else []
    return {
        "resourceSpans": [
            {
                "resource": {"attributes": attrs},
                "scopeSpans": [{"scope": {"name": "test-scope"}, "spans": list(spans)}],
            }
        ]
    }


@pytest.fixture
def clean_document() -> dict[str, Any]:
    return otlp_document(
        raw_span(ROOT, start=100, end=900),
        raw_span(CHILD, parent=ROOT, start=200, end=800),
        raw_span(GRANDCHILD, parent=CHILD, start=300, end=700),
    )


def load_dict(data: dict[str, Any]) -> list[Any]:
    return list(load_document("test.json", json.dumps(data)).spans)
