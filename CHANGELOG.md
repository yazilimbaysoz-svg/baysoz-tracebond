# Changelog — baysoz-tracebond

All notable changes to this project are documented here.
Maintained by **Baysöz Labs** <baysozlabs@proton.me>.

## [0.1.0] — 2026-12-26

### Added
- Offline OTLP/JSON trace normalization for `resourceSpans`, `spans`, and single-span documents (`model.py`).
- 23 deterministic structural-integrity rules TB001–TB023 covering identifiers, parent graph, cycles, span links, W3C `traceparent` consistency, status codes, temporal containment, resource identity, and parse errors (`oracle.py`).
- Text, JSON, and SARIF 2.1.0 reporting with stable SHA-256 fingerprints, scorecard, baseline suppression, and severity gates (`cli.py`).
- `tracebond check` and `tracebond rules` CLI commands with explicit Baysöz Labs attribution in `--version` and `--help`.
- Enterprise documentation, CI workflow, MIT license, and pytest suite.

— Baysöz Labs <baysozlabs@proton.me>
