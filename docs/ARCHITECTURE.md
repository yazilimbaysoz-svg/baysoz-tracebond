# Architecture — baysoz-tracebond

**Attribution:** Baysöz Labs <baysozlabs@proton.me> · MIT License

## Design constraints

1. Pure offline, deterministic execution: identical bytes in → identical report out.
2. Python 3.13+ standard library only; no services, no broker, no local LLM, no telemetry exfiltration.
3. Fail-closed CI semantics with explicit severity thresholds and stable fingerprints for baselining.

## Components

### `model.py` — OTLP/JSON normalization
Accepts standard OTLP/JSON `resourceSpans` envelopes, `{"spans":[...]}` wrappers, or a single span object; multiple files or `--stdin` are aggregated into a `TraceBundle`. OTLP key/value attributes are flattened into typed Python dicts. Structural parse errors are captured as `Document.parse_errors` rather than crashing, so malformed exports become `TB023` findings.

### `oracle.py` — deterministic rule engine
`audit(bundle)` builds three indices: `(traceId, spanId)`, `spanId`, and `traceId`. It then evaluates 23 rules in a fixed order and sorts findings by `(rule_id, location, trace_id, span_id, fingerprint)`:

| Group | Rules |
| --- | --- |
| Identity | TB001–TB004, TB011 |
| Parent graph | TB005–TB008, TB012, TB013, TB022 |
| Timing | TB009, TB020 |
| Propagation | TB014–TB017 |
| Semantics / resources | TB018, TB019, TB021 |
| Input validity | TB023 |

Each finding carries a 16-hex SHA-256 fingerprint over rule id, location, trace/span ids, and message, plus concrete remediation text. `scorecard()` computes integrity score, counts, and triggered rules. `sarif_report()` emits SARIF 2.1.0 with the complete rule catalog, logical locations, fingerprints, and Baysöz Labs driver metadata.

### `cli.py` — gate interface
`check` and `rules` subcommands. Supports `--format text|json|sarif`, `--output`, `--fail-on error|warning|never`, `--strict`, `--baseline`, `--max-findings`, and `--stdin`. Exit codes: `0` pass, `1` gate failure, `2` invocation/IO error. `--version` and `--help` explicitly attribute Baysöz Labs.

## Data flow

```
paths/stdin → load_bundle() → Document(s) → audit() → Finding(s)
                                                 ├→ scorecard()
                                                 └→ text | json | sarif → stdout/file
                                                          └→ CI exit status
```

## Extensibility

New rules are added by registering `(severity, title, description)` in `RULES` and emitting findings via `_make()` inside `audit()`. Because every rule has a stable id and fingerprint, baselines remain compatible across additive rule releases.

— Baysöz Labs <baysozlabs@proton.me>
