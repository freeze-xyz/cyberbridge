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

## 9D integration
- **Website evidence:** website check results attach to the business's website topic as `website_guidance`, labelled as controlled demonstration evidence. They appear in Secure specialist explanations as `controlled_demo_indicator`. Only a `business_website_observation` source may raise the website action in Action Center, and no route creates that source yet. Results are computed on read, so stored snapshots are unchanged.
- **Routes:** `GET /api/ai`, `POST /api/ai/explain` (the caller's workspace, rule-based only) and `POST /api/ai/scenario` (code-owned synthetic scenarios). A live scenario call needs `EnableSyntheticAi`, `approved: true` and a request ID. It goes through `Pilot.invoke_prepared`, the same durable ledger as the training exercises.
- **Limits:** the ledger enforces 5 attempts and an estimated USD 0.05 per deployment. It reserves each attempt before the call, makes one attempt per request ID, has no retries and stops after a token-envelope breach. Recover emergency instructions are code-owned and shown unchanged next to model output.
- **Pricing:** the AWS Price List shows Claude Haiku 4.5, global on-demand from ap-southeast-5, at USD 1.00 per million input tokens and USD 5.00 per million output tokens. With 4,096 input and 512 output tokens reserved, one attempt reserves USD 0.006656.