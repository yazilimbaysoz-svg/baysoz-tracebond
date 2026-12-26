# Market Research — Baysöz Labs (`baysozlabs@proton.me`)

## Method

Mined `/home/runner/work/_temp/existing-repos.json` (100 prior Baysöz Labs offline conformance oracles) and queried live GitHub signals via `gh search repos` and `gh search issues` for eBPF observability, OpenTelemetry profiling, and broken-trace reports.

## Live ecosystem signals

- `gh search repos "ebpf observability" --sort stars` → **deepflow** (4,345 stars, Go) confirms high demand for deep, production-grade observability tooling, but requires kernel-level agents and runtime daemons.
- `gh search repos "opentelemetry profiling"` → active 2026 work (`dd-otel-host-profiler`, `firepit`, `symbolizationprocessor`, `cprofiles`, `py-otel-profiling`) shows OpenTelemetry signal expansion is a live 2026–2027 frontier.
- `gh search issues "opentelemetry" "broken trace"` → concrete, unresolved production pain:
  - `open-telemetry/opentelemetry-lambda#2099`: "Coldstart Processor creating broken traces for cold start and next invocation"
  - `open-telemetry/opentelemetry-rust#1690`: "Broken trace example"
  - `tokio-rs/tracing-opentelemetry#242`: "#[instrument(err)] causes broken traces in Datadog"
  - `open-telemetry/opentelemetry-ebpf-instrumentation#4263`: "varnishd: backend fetches without a traceparent get an unrelated parent, and its trace id is injected downstream"
  - `dapr/dapr#10462`: "gRPC service-to-service invocation traces not propagated"

## Gap analysis against the Baysöz Labs portfolio

The existing portfolio covers span naming/semantic contracts (`baysoz-spanpact`), trace critical path (`baysoz-tracepath`), trace clock-skew/causality (`baysoz-traceskew`), W3C propagation header canon (`baysoz-propagationcanon`), and log-to-trace correlation (`baysoz-logcorr`). None performs **offline structural graph reconstruction of an exported OTLP trace** to prove causal integrity of the emitted `resourceSpans` payload: parent resolution, root existence, parent cycles, duplicate span identity, span-link target resolution, and `traceparent`-to-OTLP consistency on the exported spans themselves.

This is the precise failure mode of the open upstream issues above: broken traces are discovered only after ingestion into a backend UI, often days later, with no deterministic CI gate. `baysoz-tracebond` closes that hole by validating the exported OTLP/JSON document directly, with no collector, backend, daemon, or network access.

## Why this is not a trivial utility

- Combines graph reconstruction (parent closure, cycle detection, root analysis), cross-signal header reconciliation (W3C `traceparent` vs OTLP `flags`/identifiers), temporal containment checks, span-link resolution, and stable SHA-256 fingerprint baselining.
- 23 distinct, remediation-bearing rules mapped to real upstream defect classes.
- Deterministic, sorted, diffable text/JSON/SARIF 2.1.0 outputs with a scorecard and severity-gated CI exit codes.
- Python 3.13+ stdlib-only implementation: no heavyweight services, no local LLMs, single-command install via `uv`.

## Positioning for 2026–2027

As OpenTelemetry moves toward unified traces/metrics/logs/profiles and eBPF auto-instrumentation expands, causal integrity of emitted traces becomes a release-blocking reliability contract. `baysoz-tracebond` is the offline, deterministic pre-ingestion gate for that contract, complementing (not duplicating) Baysöz Labs' existing semantic-convention, propagation, and skew oracles.

— Baysöz Labs <baysozlabs@proton.me>
