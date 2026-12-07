# Phase 9 local release

## 9A rollback compatibility
See the rollback section in [Phase 8](phase8.md). `tests/test_rollback_compat.py` runs the deployed `5f86028` backend against snapshots written by this release.

## 9B controlled website assessment
`services/website_lab.py` still sends one HEAD request to code-owned loopback fixtures only. It reads no body, never follows redirects and accepts no user host or URL. It now also records the negotiated TLS protocol and cipher. It reports diagnostic headers, internal addresses in proxy headers and wildcard credentialed CORS, and keeps header names while discarding values. `services/web_assessment.py` has no network access. When the Secure view is built, it interprets the stored results:
- An observed exposure score where only `attention` results add points. `unknown` lowers coverage and confidence instead.
- An indicative OWASP Top 10:2025 mapping that always lists the categories it does not assess.
- Remediation tailored to sector and essential assets.
- A resolved, persisting and new comparison with the previous run.
- A self-reported website answer shown separately from the observations.

Nothing new is stored, so snapshots remain rollback-safe. Fixture observations never become business findings.

## 9C specialist readiness (live AI off)
`ai/orchestrator.py` builds Secure, Verify and Recover requests from scoped workspace records. Requests contain only allowlisted codes and opaque aliases (`ev1`...), never record IDs or workspace text. Output must match the specialist schema, cite supplied aliases only, and contain no links, contact details, markup or verification claims. Aliases map back to records with their source provenance. Every result has `requires_review: true` and `verification_status: null`. Each call makes one attempt behind a per-request and remaining-budget cost gate. Disabled AI, refusals, failures and invalid output return code-owned rule-based guidance. The provider is injected. The module cannot build an SDK client, and no HTTP route calls it yet. Tests use mocked providers only.
