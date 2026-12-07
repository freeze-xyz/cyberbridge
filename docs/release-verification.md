# Final release verification

The candidate is `develop/phase-12-final-integration`: backend `fe5cf40` merged with frontend `624fc16`, plus the report quality fixes. Production currently runs `7afc52c` with live AI enabled (1 of 5 attempts used).

Browser journeys: `examples/phase11-browser.cjs` with `CB_PLAYWRIGHT_MODULE` (local `playwright-core`) and `CB_CHROME` set. They cover desktop and mobile, both themes, English and Malay, onboarding, receptionist, knowledge, Secure, Verify, Recover, Action Center, reports, PDF pagination and sign-out, with no live AI requests.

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

## Measured indicators available now (no real users)
| Indicator | Value | Kind |
|---|---|---|
| Live Bedrock inference latency | 2,639 ms in the app, 2,478 ms in Bedrock | Verified in production (1 call) |
| Inference tokens and estimated cost | 380 input, 392 output, USD 0.002340 | Verified in production (1 call) |
| AI added reasoning | 6 new statements, 3 linking several records | Verified in production (1 call) |
| Spending control | 5-attempt durable cap, held under 16 concurrent requests | Tested locally. Production ledger shows 1 of 5 used. |
| Receptionist routing and urgency | 1.0 on 27 labelled fictional messages, 1 known negation limitation | Synthetic dataset |
| Exposure-score change (practice website) | Before profile higher than after, with each resolved check listed | Synthetic demonstration |
| Report export | 4 A4 pages for about 3.45 pages of content, no empty sections printed | Measured in the browser journey |

Task completion and recommendation usefulness need volunteer testers using the methodology above. Neither has been measured yet.

## Official competition criteria scorecard
Source: AWS CendekiAwan Amazon Bedrock webinar, 3 December 2026, slide 19. There are 8 criteria at 4 marks each (1 Poor, 2 Fair, 3 Good, 4 Excellent), for a maximum of 32.

Evidence key: **P** verified in production, **I** implemented and tested locally, **S** synthetic demonstration only, **N** not implemented or not measured.

| Criterion | Conservative score | Evidence | What holds it back |
|---|---|---|---|
| 1. Real Problem | 3 | **I** Problem framed around nontechnical Malaysian SMEs with local escalation (Cyber999, NSRC 997, JPDP), bilingual | **N** No interviews or data from real SMEs |
| 2. Fresh Idea | 3 | **I** One workspace that connects Secure, Verify and Recover. **S** Bedrock explains how the risks connect. **I** Receptionist front door. | Individual checks resemble existing tools |
| 3. Built on AWS | 4 | **P** Bedrock Haiku 4.5 live from ap-southeast-5, Lambda, API Gateway REST with a Cognito authorizer, DynamoDB with point-in-time recovery, S3 behind CloudFront with OAC, least-privilege IAM, CloudWatch evidence | Only 1 live inference so far, by design |
| 4. Easy to Use | 3 | **I** Redesigned UI, receptionist, plain-language recommendations, English and Malay, light and dark themes, 320 to 1440 px layouts, contrast checks | **N** No usability testing with real users |
| 5. Clear Impact | 2 | **P** Cost and latency per AI explanation. **S** Exposure-score reduction on the practice site. Measurement method ready. | **N** No real task-completion or outcome data |
| 6. Usable in Real Life | 2 | **P** Invite-only authenticated beta with 5 testers, tenant isolation tested locally, rollback-safe | **N** Two-tester production isolation check pending. Website checks cover only the practice site. Workspace AI stays rule-based by policy. |
| 7. Can Grow | 3 | **P** Serverless pay-per-request stack, about USD 0.002 per explanation. **I** Multi-tenant model and report API. | **N** Real-site scanning, more languages and integrations not built |
| 8. Clear Pitch | 2 | **I** Demonstration journey below and recorded evidence | **N** Pitch and recording not yet produced |
| **Total** | **22 / 32** | | Raising Clear Impact, Usable in Real Life and Clear Pitch has the most effect |

## Demonstration journey (fictional business, about 5 minutes)
Use one prepared fictional tester. State on screen that the business and results are fictional.
1. **Receptionist:** type "We think someone used our email password". The receptionist detects urgency, shows the fixed emergency steps first and links to Recover.
2. **Secure:** answer the assessment with no second sign-in step and no tested backups. Findings appear marked self-reported, each with remediation steps.
3. **Verify:** review a fictional message asking for a one-time code. Indicators appear as observed in submitted fields, and the app explicitly says the message's authenticity is undecided.
4. **Recover:** report the exposure from the Verify review. A checklist with the "Act now" steps appears. Complete one step.
5. **Bedrock:** in AI Assistant, run the account-exposure scenario with consent, using one live attempt. Show the rule-based and Bedrock answers side by side, the "added by the model" counts, tokens, cost, latency and the remaining allowance.
6. **Report:** generate it and show the executive summary, the ranked recommendations without duplicates, each with evidence, and the PDF export.
7. **Reassessment:** answer MFA yes and run the practice website check "after". The finding moves to user-reported resolved, the score falls, and resolved checks are listed. Point out that nothing is marked independently verified.

Keep at least 2 live attempts: one for the recording and one spare.
