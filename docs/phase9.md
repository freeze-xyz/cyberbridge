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
## First live Bedrock inference (competition evidence)
On 2026-12-07 an invited tester ran the built-in fictional account-exposure scenario once on the deployed application. This is a synthetic demonstration, not a real business outcome. No workspace data, identifiers or personal information were sent. The deployed backend and frontend are commit `7afc52c`.

| Evidence | Value | Source |
|---|---|---|
| Model and inference profile | Claude Haiku 4.5, `global.anthropic.claude-haiku-4-5-20251001-v1:0`, called from ap-southeast-5 | Lambda configuration, UI |
| Bedrock invocations | 1, with no client or server errors | CloudWatch `AWS/Bedrock` for that ModelId |
| Input and output tokens | 380 and 392 | Pilot ledger, CloudWatch `InputTokenCount`/`OutputTokenCount`, UI |
| Estimated cost | 380 × USD 1/M + 392 × USD 5/M = USD 0.002340 (estimate, not a bill) | Ledger `estimated` = 2340 micro-USD |
| Latency | 2,639 ms measured by the application around the call. Bedrock `InvocationLatency` was 2,478 ms and the Lambda invocation took 2,921 ms. | Ledger, CloudWatch, Lambda REPORT |
| Validation | Ledger status `validated`: schema, evidence aliases and content safety passed, with no fallback | Ledger |
| Reasoning added beyond rules | 6 new statements, 3 linking several evidence items | UI difference panel |
| Remaining allowance | 4 of 5 attempts. USD 0.006656 reserved estimate replaced by the USD 0.002340 actual estimate. | Ledger revision 2 |

Capture the UI comparison (rule-based baseline and Bedrock reasoning) as a screenshot for the presentation. The ledger stores counters only, not model text.

## Known issues for the next phase
- **Optional extra asset during onboarding (validation and usability bug).** Onboarding step 3 has an optional "Extra asset name" and "Extra asset type". Filling in only one of them sends an incomplete asset, so the whole onboarding submission is rejected. Name only gives "Choose a supported asset type". Type only gives "label must be nonblank printable text of up to 120 characters", an internal field name. Both fields together work. Fix: in the browser, send the asset only when both are filled and otherwise show a field-level message, and make the server message user-friendly. Add frontend and API tests for name only, type only, both, and neither.