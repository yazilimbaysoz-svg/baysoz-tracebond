# baysoz-tracebond

[![CI](https://github.com/yazilimbaysoz-svg/baysoz-tracebond/actions/workflows/ci.yml/badge.svg)](https://github.com/yazilimbaysoz-svg/baysoz-tracebond/actions/workflows/ci.yml)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![SARIF 2.1.0](https://img.shields.io/badge/SARIF-2.1.0-purple.svg)](https://docs.oasis-open.org/sarif/sarif/v2.1.0/)
[![Baysöz Labs](https://img.shields.io/badge/Bays%C3%B6z%20Labs-baysozlabs%40proton.me-orange.svg)](mailto:baysozlabs@proton.me)

**Offline OTLP trace structural-integrity oracle for orphan spans, broken links, traceparent conflicts, cycles, and trace fragmentation with deterministic SARIF CI gates.**

Built by **Baysöz Labs** (`baysozlabs@proton.me`). Zero services, zero network calls, zero LLMs, zero runtime dependencies.

## Why

Distributed traces silently rot in production: a collector drops the parent span, a W3C propagator overwrites the trace-id, a queue consumer emits an async link whose target was never exported, or a clock skew makes a child appear before its parent. Dashboards still render a "trace", but the causal graph is broken. `baysoz-tracebond` turns OTLP/JSON trace exports into a verifiable structural contract enforced in CI before telemetry reaches production.

## Install

```bash
uv pip install baysoz-tracebond
# or from source
uv venv && uv pip install -e .
```

Requires Python 3.13+. Entry point: `tracebond`.

## Architecture

```
OTLP/JSON files or stdin
        │
        ▼
model.py  ── normalize resourceSpans/scopeSpans/spans + OTLP key/value attributes
        │
        ▼
oracle.py ── 23 deterministic rules (TB001–TB023) → findings + fingerprints
        │
        ├──▶ text | json | SARIF 2.1.0 report
        └──▶ scorecard + CI exit gate (--fail-on / --strict / --baseline)
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/MARKET_RESEARCH.md](docs/MARKET_RESEARCH.md) for the full design and ecosystem justification.

## Real CLI output

```console
$ tracebond --version
tracebond 0.1.0 — Baysöz Labs <baysozlabs@proton.me>

$ tracebond check clean.json
baysoz-tracebond 0.1.0 — Baysöz Labs <baysozlabs@proton.me>
documents=1 spans=2 traces=1 links=0 errors=0 warnings=0 integrity_score=100.0
PASS: zero structural integrity findings.
```

Adversarial input (orphan span + inverted timestamps + broken link + conflicting traceparent + missing service.name):

```console
$ tracebond check adversarial.json --format text
baysoz-tracebond 0.1.0 — Baysöz Labs <baysozlabs@proton.me>
documents=1 spans=1 traces=1 links=1 errors=4 warnings=3 integrity_score=54.0
findings=7:
  [ERROR] TB005 missing-parent @ adversarial.json#spans[0]
      Orphan span: parentSpanId 1111111111111111 is absent from trace aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.
      fix: Ensure the parent span is exported or fix broken context propagation at the service boundary.
  [ERROR] TB009 invalid-timestamps @ adversarial.json#spans[0]
      Invalid interval start=200 end=100.
      fix: Ensure monotonic, positive Unix nanosecond timestamps.
  [WARNING] TB010 broken-span-link @ adversarial.json#spans[0]
      Link target cccccccccccccccccccccccccccccccc/4444444444444444 not present in export.
      fix: Export linked spans together or ingest their traces before enforcing link integrity.
  [ERROR] TB012 missing-root @ adversarial.json#spans[0]
      Trace aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa has 1 spans but no root.
      fix: Capture root spans or reconstruct missing parents from upstream services.
  [ERROR] TB014 traceparent-trace-mismatch @ adversarial.json#spans[0]
      traceparent trace-id bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb != span traceId aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.
      fix: Inspect the exporter, propagator, or collector pipeline for this trace.
  [WARNING] TB016 traceparent-flag-conflict @ adversarial.json#spans[0]
      traceparent sampled=1 conflicts with OTLP flags sampled=0.
      fix: Inspect the exporter, propagator, or collector pipeline for this trace.
  [WARNING] TB021 missing-service-name @ adversarial.json#spans[0]
      Resource is missing service.name.
      fix: Set resource attribute service.name on the SDK or Collector resource processor.
$ echo $?
1
```

## Usage

```bash
tracebond check traces/*.json --format sarif --output tracebond.sarif
tracebond check --stdin < export.json --strict
tracebond check traces/ --baseline tracebond.sarif --fail-on error
tracebond rules
```

`--baseline` suppresses previously acknowledged findings by SHA-256 fingerprint, enabling ratcheted CI adoption. `--max-findings` caps report size. Exit codes: `0` gate passed, `1` gate failed, `2` invalid invocation/output path.

## Library API

```python
from baysoz_tracebond.model import load_bundle
from baysoz_tracebond.oracle import audit, sarif_report, scorecard

bundle = load_bundle(["trace.json"])
findings = audit(bundle)
print(scorecard(bundle, findings))
print(sarif_report(findings, "0.1.0", "trace.json")["version"])
```

## Rule catalog

Run `tracebond rules` for all 23 rules (TB001–TB023). Coverage includes identifier validity, duplicate spans, missing/cyclic/cross-trace parents, timestamps, span links, W3C `traceparent` consistency, OTLP status codes, temporal containment, `service.name`, root integrity, and JSON parse errors.

## Quality & security

```bash
uv venv && uv pip install -e . && uv pip install pytest
uv run pytest -q
ruff check --select E,F,W,S,B .
semgrep --config p/default --error .
```

See [SECURITY.md](SECURITY.md) and [PLAN.md](PLAN.md).

## Attribution

Copyright (c) 2026 **Baysöz Labs** — `baysozlabs@proton.me`. Released under the [MIT License](LICENSE).
