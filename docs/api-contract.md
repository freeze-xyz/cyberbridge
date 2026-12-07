# CyberBridge API contract (Phase 10)

> **Vibe Security conversation:** the `/api/chat/*` contract, provenance values, cards and errors are in
> [`docs/vibe-security.md`](vibe-security.md). Additive change to Secure: `GET /api/secure` now includes
> `secure.website_check = {available, scope, message}`. Show `message` and hide the check form when `available` is false.

All routes are same-origin under `/api/`. Production requests send `Authorization: Bearer <access token>`, and local development uses the loopback session. JSON bodies are limited to 32 KiB, must use `content-type: application/json`, and reject unknown or duplicate fields with `400`.

Errors return `{"error": "..."}`. Field-level validation errors also include `"field"`, which is additive and doesn't change existing clients. Status codes: `400` validation, `401` not signed in, `403` access denied, `404` unavailable, `409` conflict, `413` too large, `429` limit, `503` unavailable. Every existing route keeps its previous shape.

## Changed: onboarding extra asset
`POST /api/onboarding`, `assets: [{label, kind}]`
- Both fields empty or missing means no asset. Send it as is, with no client filtering needed.
- Only one field filled returns `400` with `field: "extra_label"` or `"extra_kind"`. A non-object item returns `field: "extra_asset"`. Show the message next to that field.

## New: receptionist
`POST /api/receptionist` `{message: string (1–600), locale?: "en"|"ms"}`
```json
{"route": "secure|verify|recover|null", "urgent": false, "signals": ["money"], "emergency": ["code-owned step", "..."],
 "reply": "string", "next": {"label": "string", "page": "secure|secure-findings|verify|recover-new|recover-case-<id>|services"},
 "articles": [ArticleSummary], "topics": ["mfa"], "workspace": {"open_cases": 0, "open_findings": 0, "active_reviews": 0},
 "provenance": "rule_based", "stored": false}
```
- When `urgent` is true, show `emergency` first and prominently.
- `next.page` is a route hash without `#`.
- The message is never stored, logged, echoed or sent to a model.

## New: knowledge library
- `GET /api/knowledge` → `{articles: [ArticleSummary]}`
- `GET /api/knowledge/<id>` → `{article: Article}` or `404`
- `POST /api/knowledge/search` `{query: string (1–200), locale?: "en"|"ms", module?: "secure"|"verify"|"recover"}` → `{articles: [ArticleSummary]}`, up to 5

An `ArticleSummary` is `{id, module, title, summary, urgent}`. An `Article` adds `steps: [string]` (English), `codes: [string]` and `references: [{label, url}]`. The URLs are official sources only. Open them with `rel="noopener noreferrer"`.

## Extended: specialist explanation
`POST /api/ai/explain` `{module}` keeps its previous fields and adds:
- `articles: [ArticleSummary]`
- `connections: [{id, priority, statement, first_step, modules: [..], evidence: [{id, kind, source_provenance}], uncertainty, provenance: "rule_based", articles: [id]}]`. These are cross-service links for this module.
- `priorities: [{title, reason, target, evidence}]`. These are ranked next actions: open incidents first, then connected risks, then findings.

`source_provenance` is one of `self_reported`, `observed`, `user_reported` or `controlled_demo`. Label them for the user. `verification_status` is always `null`.

`POST /api/ai/scenario` and `GET /api/ai` are unchanged. Synthetic scenarios carry no `connections` or `priorities`.

Phase 12 additions (additive):
- Each priority adds `topics: [code]` and `articles: [id]`. Titles are plain language. A Secure gap that a connection already covers is merged into that connection and not listed again.
- Connections add `topics: [code]`, the Secure gaps they cover.

## New: report
`GET /api/reports/summary`, or `POST /api/reports/summary` `{locale?: "en"|"ms"}`
```json
{"report": {"version": 1, "generated_at": "ISO-8601", "locale": "en", "business": "string", "sector": "string", "disclaimer": "string"},
 "summary": {"assets": 0, "coverage": {}, "open_findings": {"high": 1}, "actions": {"open": 2}, "active_reviews": 0,
             "incidents": {"open": 0, "contained": 0, "closed": 0}},
 "executive_summary": {"headline": "string", "points": ["string"], "first_action": "string|null", "basis": "string"},
 "priorities": [], "connections": [],
 "secure": [{"title", "priority", "status", "provenance": "self_reported", "asset", "steps": [], "confirm"}],
 "improvements": {}, "website": null | {"target", "label", "score", "band", "confidence", "statement", "findings": [], "comparison"},
 "verify": [{"label", "recorded_at", "provenance", "indicators": ["title"]}],
 "recover": [{"title", "status", "urgency", "next_action", "progress": {"done", "total"}, "reporting": [{"label", "url"}]}],
 "articles": [ArticleSummary]}
```
- Always show `report.disclaimer`.
- `website.target` is `controlled_demonstration` for practice results. Show `website.label`, and never present those results as the business's own site.
- The report contains no raw evidence, message text, invoice fields or account numbers.
- For a printable view, render this JSON in the browser. The API doesn't produce PDF or HTML.
