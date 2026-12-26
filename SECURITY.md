# Security Policy — baysoz-tracebond

**Maintainer:** Baysöz Labs <baysozlabs@proton.me>

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |

## Threat model

`baysoz-tracebond` is an offline, read-only analyzer. It never opens network sockets, never executes external commands, never loads local LLM weights, and never writes outside the explicit `--output` path. Input is untrusted OTLP/JSON from CI artifacts or span exports.

Mitigations:
- Structured JSON parsing only (`json.loads`); no `eval`, `exec`, `pickle`, or `yaml.load`.
- Bounded string/hex validation via compiled regexes; no shell interpolation of input values.
- All filesystem reads come from CLI-provided paths or stdin; errors are surfaced as `TB023` findings or exit code `2`.
- Deterministic SHA-256 fingerprints prevent ambiguous baseline suppression.

## Reporting a vulnerability

Email **baysozlabs@proton.me** with reproduction steps and affected version. Please do not open public issues for sensitive reports. Baysöz Labs will acknowledge within 72 hours and coordinate a fix and disclosure.

— Baysöz Labs <baysozlabs@proton.me>
