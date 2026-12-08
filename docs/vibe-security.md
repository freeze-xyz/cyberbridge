# Vibe Security conversation (shared API contract)

A nontechnical SME owner describes a problem in English or Bahasa Malaysia. CyberBridge screens it for emergencies,
investigates with the existing Secure, Verify and Recover functions as validated tools, proposes actions as
confirmation cards and records the outcome. One shared Bedrock model, no autonomous agents.

```
message ─► bounded JSON ─► emergency screen (code-owned, always first) ─► redaction + handles
        ─► [AI on, approved, consented] Converse call 1 (tools) ─► up to 5 validated tools ─► Converse call 2 (answer)
        ─► [otherwise or on any failure] rule-based tools and code-owned text, labelled rule_based
        ─► turn saved in the business workspace (redacted) ─► user confirms a card ─► existing scoped endpoint
```

Implementation: `backend/cyberbridge/platform/chat_service.py`, `ai/converse.py`, `ai/redact.py`, `Pilot.invoke_converse`
in `ai/pilot.py`. Tests: `tests/test_vibe_security.py`, `tests/test_classification_fixes.py`. Offline evidence:
`python -B examples/vibe-security-demo.py` (scripted model) and `--rules`.

## Status: conversational AI is prepared, not active

Live conversation inference needs **all** of: `EnableSyntheticAi=true` with an approved model (existing pilot),
the new `EnableConversationAi=true` parameter (default `false`, sets `CB_CHAT_AI`), and `consent: true` on the turn.
Until then every turn runs in `rule_based` mode with the same tools, emergency steps and cards.

The integrated frontend (`frontend/integration/conversation.js`, `chat-api.js`) sends every turn to this API when
`/api/chat/status` exists, passes the user's per-turn consent, restores the current conversation on reload, renders the
server's pending card list and asks for every Secure answer before confirming a reassessment. It falls back to the older
receptionist flow only when the chat API is absent (404).

### Prepared live configuration (not active)

| Setting | Release now | Proposed for live activation (separate approval) |
|---|---|---|
| `EnableSyntheticAi` / `AiFoundationModel` | `true` / `anthropic.claude-haiku-4-5-20251001-v1:0` (global profile) | unchanged |
| `EnableConversationAi` | `false` | `true` |
| `AiMaxRequests` / `AiBudgetMicroUsd` | `100` / `1000000` | proposed `400` / `5000000` (code and template ceilings) |
| `AiMaxPerWorkspace` | `8` | proposed `0` (no per-workspace cap; the global caps still bind) |
| Model calls per turn, retries | 2, none | unchanged |

Disclosure for the UI and pitch: inputs must be fictional; the Haiku 4.5 global inference profile may process a request
in any supported AWS Region outside Malaysia; only redacted text, coded context and tool results are sent; pasted
messages, links and invoices are never sent or stored; AI output needs human review and never verifies anything.

## Endpoints

All routes also work under `/api/guest/…` with the `x-cyberbridge-guest` header. Bodies are JSON up to 32 KB.

| Method and path | Body | Response |
|---|---|---|
| `GET /api/chat/status` | none | `{ai, locales, limits, policy}` |
| `GET /api/chat/conversations` | none | `{current: Conversation or null}` (latest unexpired, for session continuity) |
| `POST /api/chat/conversations` | `{locale?: "en"|"ms"}` | `Conversation` |
| `GET /api/chat/conversations/{chat-<32hex>}` | none | `Conversation` |
| `DELETE /api/chat/conversations/{id}` | `{}` | `{deleted: true}` |
| `POST /api/chat/conversations/{id}/turns` | `TurnRequest` | `Turn` |
| `POST /api/chat/conversations/{id}/cards/{card-N}/confirm` | `{request_id, edits?}` | `ConfirmResult` |

Reports keep using `GET` or `POST /api/reports/summary`. The manual Secure, Verify and Recover pages are unchanged.

### Schemas

```text
ai = {available: bool,
      reason: null | "conversation_ai_disabled" | "pilot_disabled" | "configuration_issue" | "limit_reached",
      allowance: null | {attempts_used, attempts_limit, attempts_remaining, reserved_micro_usd, budget_micro_usd,
                         stopped, workspace_limit?, workspace_remaining?},
      calls_per_turn: 2, consent_required: true}
limits = {message_chars: 1200, turns: 10, artifacts: 3, ttl_seconds: 28800}

Status additions: focus_options: ["secure","verify","recover"], capabilities: {available: [string], unavailable: [string]}
Create body: {locale?, focus?: "secure"|"verify"|"recover"}   // focus guides the model; all tools stay available

Conversation = {conversation_id, locale, focus, created_at, expires_at, turns: [Turn], cards: [Card],
                limits: {turns_remaining}}

TurnRequest = {request_id: 32 lowercase hex (idempotency key), message: 1..1200 chars, locale?: "en"|"ms",
               consent?: bool (default false; true is required for a model call),
               artifacts?: [Artifact] (max 3)}
Artifact = {kind: "message", sender, subject, body, identity?, trusted_domain?}
         | {kind: "url", url, trusted_domain?}
         | {kind: "invoice", previous: Invoice, incoming: Invoice, reference_confirmed: bool}
Invoice  = {supplier?, reference?, amount?, bank?, account?, instructions?}   (same rules as Verify)

Turn = {turn_id, request_id, created_at, locale,
        user_text,                       // redacted copy that was stored and, in AI mode, sent
        mode: "ai" | "rule_based",
        reason: null | "conversation_ai_disabled" | "pilot_disabled" | "consent_required" | "limit_reached"  // limit_reached wins over consent_required
              | "invalid_output" | "ai_incomplete" | "provider_<code>",
        emergency: {urgent: bool, steps: [string], provenance: "rule_based"},   // show first, never model text
        blocks: [TextBlock | ToolBlock],  // first block is the reply text
        action_cards: [Card]  (pending cards of the conversation),
        handles: [{handle: "a1", kind}],
        redactions: {link?, email?, phone?, id_number?, number?, secret?: count},
        validation: null | {passed: true} | {passed: false, rule: "length" | "control_characters" | "link" | "contact_or_markup"
                    | "long_number" | "guarantee" | "action_claim" | "verification_claim" | "unbacked_proposal" | "invalid_request"},
        next_action: null | string,        // the single most important next step (AI or rule-based); also first line of the text
        follow_up: null | {question: string | null, options: [string] (max 3, each max 80 chars)},  // tap to fill the composer
        focus: null | "secure" | "verify" | "recover",
        // reason adds "ledger_busy" (shared ledger contention, rule-based fallback)
        // triage_incident data adds reported: {exposures, symptoms} and, when a model assumption was dropped, adjusted: [string]
        usage: null | {model_calls, input_tokens, output_tokens, estimated_usd},
        requires_review: true, verification_status: null}
TextBlock = {type: "text", text, provenance: "ai_generated" | "rule_based"}
ToolBlock = {type: "tool_result", tool, status: "ok" | "error", summary, data, selected_by: "ai" | "rules",
             provenance: "observed" | "user_reported" | "workspace_records" | "reference" | "proposal" | null}

Card = {card_id: "card-N", type: "create_incident" | "update_action" | "record_assessment", title, description,
        prefill, requires_confirmation: true, status: "pending" | "done" | "superseded", expires_at,
        result_ref? (after confirmation), confirmed_at?}
  create_incident.prefill   = {exposures, symptoms, resources}            edits: same keys
  update_action.prefill     = {action_id, status}                         edits: none
  record_assessment.prefill = {answers: {key: yes|no|unsure|not_applicable}, incident_id, questions: [{key, title}],
                               missing: [key]}                            edits: {answers}
ConfirmResult = {result: "done" | "already_done", card, workspace, next_cards: [Card]}
```

### Provenance shown to the user

| Value | Meaning | UI label suggestion |
|---|---|---|
| `observed` | Indicator found by an offline check of the submitted fields | "Observed in what you pasted" |
| `user_reported` | Triage from what the business reported | "From your report" |
| `workspace_records` | Records already in the workspace, each with its own provenance | "From your records" |
| `reference` | CyberBridge guide | "Guide" |
| `proposal` | A card that changes nothing until confirmed | "Needs your confirmation" |
| `ai_generated` | Model interpretation of the above | "AI interpretation" |
| `rule_based` | Code-owned text | "CyberBridge rules" |

### Errors

Existing shape `{error, code?, field?}`. 400 validation (`field` names the input, for example `message`, `artifacts`,
`consent`, `answers`), 401 session ended, 404 unknown or expired conversation or card, or another business's,
409 turn limit, superseded card, concurrent change or different reuse of a request ID, 413 or 415 body size or type,
429 guest session limit, 503 storage. AI limits and provider failures never fail a turn: the turn returns 200 with
`mode: "rule_based"` and a `reason`.

### Client rules

- Show `emergency.steps` first whenever `urgent` is true.
- Send a fresh `request_id` per new message. Resend the same one only to retry the same message.
- Show the consent checkbox only when `ai.available` is true. Explain that inputs must be fictional.
- Render cards with their `title`, `description` and a confirm button. For `record_assessment`, show every question with
  the prefilled answer and require answers for `missing` before confirming.
- After a confirm, refresh the affected page data from `workspace` and add `next_cards`.
- Never present `observed` indicators as proof, or completion as verified.

## Revised conversational data policy (prepared, not active)

Applies when `EnableConversationAi=true` is approved:

- Fictional inputs only, stated in the UI. Explicit consent on every turn that may call the model.
- The user's message is redacted (links, email addresses, phone numbers, MyKad-style numbers, long digit runs, values
  after password or code keywords) before storage and before any model call.
- Pasted messages, links and invoices stay outside the model context. Tools analyse them offline in the request and
  return only indicator codes, titles, field states and limitations. Raw pasted content is never stored.
- Business context reaches the model only as fixed codes and opaque aliases (`t1`, `i1`), never record IDs, asset
  labels or free text. Each AI turn's notes list open incidents and checklist steps by alias with their code-owned
  titles, so a single tool round can propose a progress update.
- Tool arguments are validated against strict schemas (enums, handle patterns, no extra fields). Unknown tools,
  bad arguments and calls beyond five per turn return errors and are never executed.
- Every change is a card that the user confirms. Confirmation calls the existing scoped endpoint with a request ID
  derived from the card, so it is idempotent. Ownership is checked on every read and write.
- Pasted items are always checked before the first model call (`selected_by: "required"`). The model receives only the
  sanitized results and cannot skip or repeat those checks; it still chooses the other tools.
- Model text is rejected (rule-based fallback) if it contains links, email addresses, markup or long numbers, a guarantee,
  a claim that an action was performed, or a positive verification claim ("the sender is verified", "confirmed fraud").
  Negated uncertainty ("could not be verified", "not independently verified") is allowed. Each rejection records only a
  reason code in `validation.rule`; the rejected text is never stored or logged. Model output can never set a
  verification status.
- The global inference profile may process requests outside Malaysia. Only fictional data is allowed for that reason.

## Limits and cost

- At most 2 model calls per turn (one tool round, then the answer), no automatic retry, Bedrock read timeout 9 s,
  Lambda timeout 25 s. The second call is text-only: it receives the sanitized tool results as data and no tool
  definitions (no toolConfig), so the model cannot request another tool round.
- Each call is one ledger attempt. Code and template ceilings are 400 attempts and USD 5 (estimated). The per-workspace
  cap is `AiMaxPerWorkspace` (0 to 400; 0 means none). The ledger is never reset; counts so far stay in force.
- Many visitors reserving at the same moment can exhaust the ledger's four optimistic retries. That turn then falls back
  to rules with `reason: "ledger_busy"`; no attempt is lost or double-counted.
- The ledger reserves 8,192 input tokens plus 512 output tokens per call, 10,752 micro-USD at the configured
  USD 1 / USD 5 per million rates. A reservation counts against the USD 1 budget even when the call uses less, so the
  budget allows about 92 more calls (one earlier attempt already holds 6,656 micro-USD), below the 100-attempt cap.
- Measured request sizes in the offline demo: 7,800 to 12,200 characters per call, roughly 2,200 to 3,500 input
  tokens. The scripted demo has three turns and six calls. At about 300 output tokens per call, one such workflow is
  estimated at USD 0.02 to 0.03 actual cost, but it consumes six attempts and about USD 0.065 of the reservation
  budget. Real token counts need one approved live run.

## Expansion architecture (not implemented, not exposed)

| Extension | Safeguards required | Dependencies | Limitations |
|---|---|---|---|
| Authorized external website assessment | Proof of domain ownership (file under `/.well-known/` or DNS TXT); resolve once and connect only to public addresses with the connection pinned; HTTPS port 443, one HEAD request, no redirects, 3 s timeout, 16 KB header cap; per-domain and per-workspace rate limits; consent and audit record; block loopback, link-local, private and IPv6 private ranges (including the Lambda Runtime API) | `website_lab.summarize` reuse, ownership verification flow, a DNS library for TXT records | Passive headers and TLS only, not a penetration test. Legal review for third-party sites. |
| Screenshot and document analysis | Quarantine and validation before storage, private encrypted bucket, decode-and-re-encode images, size caps, malware scanning for documents, no direct rendering, membership check on every read, expiry | S3 bucket with SSE, IAM change, image or document parser | Text extraction errors. Personal data in images. |
| Continuous monitoring | Explicit opt-in per asset, ownership proof, schedules with caps, alert de-duplication, data retention policy | EventBridge Scheduler, queue, notification channel | Ongoing cost. False positives. |
| Additional security tools | Same tool contract: strict schema, read-only or card-only, provenance on results, tests with injected providers | New deterministic functions under `services/` | Each tool adds prompt size and cost. |
| Authorized automated remediation | OAuth with least scope per provider, explicit confirmation per change, dry run, reversible changes only, audit log, emergency stop | Google Workspace or Microsoft 365 admin APIs, token storage in a vault | Provider permissions. Liability for changes. |
| Industry-specific integrations | Data minimization, contracts with providers, sector rules (PDPA, healthcare, finance) | Partner APIs | Per-integration maintenance. |
