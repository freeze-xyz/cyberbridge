# Final release verification

The candidate is the backend at `develop/phase-10-backend` plus the redesigned frontend from the Codex worktree. Production currently runs `7afc52c` with live AI enabled (1 of 5 attempts used).

## Automated gates (run before every deployment)
```powershell
$env:PYTHONPATH = (Resolve-Path .\backend).Path
python -B -X dev -W error -m unittest discover -s tests -v   # includes the frontend Node checks
python -B .\scripts\evaluate-ai.py                           # offline AI evaluation thresholds
sam validate --lint --template-file template.yaml --region ap-southeast-5
sam build --no-cached --template-file template.yaml
```
`tests/test_release_verification.py` covers:
- Every route rejects requests without sign-in before any business logic runs.
- New routes work through the production REST adapter only with valid claims, and return `no-store` and `413` on oversized bodies.
- Malformed bodies never cause a 5xx, and unexpected exceptions return a sanitized 500.
- Phase 10 routes never change the stored workspace revision.
- 16 simultaneous live attempts against a cap of 5 reach the model exactly 5 times.
- The documented contract keys are present.
- Rollback round trip against the live release `7afc52c`.

## Deployment compatibility
| Area | Phase 10 change | Compatible with live `7afc52c` |
|---|---|---|
| Stored snapshots | None. The new routes are read-only, and onboarding writes the same shape. | Yes. Round trip tested in both directions. |
| Pilot ledger | Unchanged item and keys | Yes. Counters persist (1 of 5 used). |
| Template, IAM, parameters | Unchanged | Yes. Code-only change set expected. |
| API | Additive routes and fields. The onboarding `field` key is additive. | Old frontend keeps working. |
| Frontend | New pages from the Codex worktree. Deploy them only together with this backend. | The old backend doesn't have the new routes (404), so ship backend first. |

Release order:
1. Backend change set, code only. Review it: no replacements, no IAM changes, and `EnableSyntheticAi`, `AiFoundationModel` and the rates passed exactly as live.
2. Smoke tests.
3. Frontend upload from an explicit manifest.
4. Cache invalidation.
5. Smoke tests again.

## Rollback procedure
1. **Frontend only broken:** re-upload the `7afc52c` frontend manifest (`cb-front.ps1 -Commit 7afc52c`), then invalidate the cache.
2. **Backend broken:** create a change set from a clean `7afc52c` checkout with the same parameters, verify the artifact against the commit, execute it, then upload the `7afc52c` frontend. Data needs no migration.
3. **AI misbehaving:** deploy a change set with `EnableSyntheticAi=false`. This removes the Bedrock policy and sets `CB_LIVE_AI=false`. The ledger stays as it is.
4. **Data incident:** the table has point-in-time recovery and `DeletionPolicy: Retain`. Restore to a new table and investigate. Never overwrite the live table.
5. **After any rollback:** run the smoke tests, check `UPDATE_COMPLETE` and the Lambda code hash, and record the result.

## AI accuracy evaluation
`examples/phase10-ai-evaluation.json` holds 28 labelled fictional receptionist messages in English and Malay (urgent, non-urgent, off-topic and injection), 10 cross-service connection cases, and a 7-item review rubric for live responses. Current result: route accuracy 1.0, urgent recall 1.0, urgent precision 1.0, article hit rate 1.0, connection exact match 1.0.

These figures come from a fixed set written alongside the rules. They catch regressions but do not measure real-world accuracy. One known limitation is excluded from scoring: negation ("we are not hacked") triggers urgency, which errs on the safe side.

For the live model, score each remaining attempt with the rubric by two independent reviewers, and report agreement.

## Measurable impact methodology
Use fictional businesses and volunteer testers only, with no real business data. For each metric, measure the same tasks with and without CyberBridge, or before and after.

| Metric | How to measure | Source |
|---|---|---|
| Time to the right service | Seconds from opening the app to reaching the correct page, across 10 scripted scenarios | Stopwatch or screen recording |
| Triage accuracy | Share of scenarios routed correctly by testers with the receptionist vs. without | Scenario sheet |
| Emergency step visibility | Share of urgent scenarios where the tester saw and followed the code-owned emergency steps first | Observation |
| Security improvement cycle | Change in open findings and website demo score between first and second assessment | Report `summary`, website `comparison` |
| Recovery progress | Checklist steps completed per case within the session | Report `recover.progress` |
| Comprehension | 5-question quiz on the explanation, comparing rule-based only vs. with model reasoning | Quiz score |
| AI added value | New statements and cross-evidence statements per live attempt, plus rubric score | Scenario `difference`, rubric |
| Cost per AI explanation | Ledger estimate per attempt (first attempt USD 0.002340) | Pilot ledger, CloudWatch |

Report the median and range, the number of testers and every limitation. Small fictional samples show feasibility, not population effect.

## Competition criteria self-assessment
The official CendekiAwan 2026 rubric was not found in the public sources checked. The rows below use commonly used criteria as an assumption. Replace them with the official rubric when it is available.

| Assumed criterion | Evidence available | Gap |
|---|---|---|
| Problem relevance (Malaysian SMEs) | Malaysia-specific escalation (Cyber999, NSRC 997, JPDP), bilingual content | User research with real SMEs not done |
| Use of AWS and Amazon Bedrock | Live Haiku 4.5 through the global profile from ap-southeast-5, with CloudWatch and ledger evidence. Serverless on Lambda, API Gateway, DynamoDB, Cognito, S3 and CloudFront. | Only 1 live call so far, by design |
| Technical quality | 180+ automated tests, rollback tests against deployed releases, least-privilege IAM | Authenticated two-tester check pending |
| Security and responsible AI | Workspace data never sent to a model, alias-only prompts, output validation, durable spend cap, human review | Page shell is public. Revoked tokens remain valid for up to 1 hour. |
| Innovation | Cross-service reasoning that connects Secure, Verify and Recover, with measured AI difference | Real-site website checks not implemented |
| Usability and demo | Redesigned frontend in progress (Codex) | Recording not yet made |
| Impact and feasibility | Methodology above, cost of about USD 0.002 per explanation | Impact study not run |
