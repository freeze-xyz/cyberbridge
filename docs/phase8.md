# Phase 8 local release

The development branch starts at Phase 6 commit `5f86028de1234ee2febfd464a2a27a775187c4b6`, a descendant of official Phase 5 `fd4e505`. Phase 8 is prepared for a later authorized release review. The public beta remains on its prior release.

## Recover and current evidence

Action records keep a short title and an independently bounded instruction body. Existing workspace snapshots and existing request receipts remain readable. On case creation, the server atomically creates the case and its three actions. Completing a step records the guidance displayed for that step at the time of completion. Subsequent reassessments can change guidance for outstanding work while leaving completed records intact. Reopening an item is an explicit status change.

Reported urgent signals can change the playbook. Mixed signals surface adjacent safety actions and uncertainty. The form can present approved immediate guidance even if saving is unavailable. A recent scoped MFA gap can add platform-specific follow-up after containment. A later reported resolution changes that follow-up to confirmation. Scoped findings older than 90 days are historical for guidance. A live, redacted invoice report can prioritize independently confirming changed payment details. Its comparison remains an observation from submitted fields. None of these rules creates independently verified findings.

## Rollback compatibility
Stored action records keep exactly the Phase 6 fields (`business_id`, `record_id`, `title`, `status`, `incident_id`, `finding_id`) and titles of at most 120 characters. Step instructions are stored in `action_instructions` inside the recovery case record. The deployed Phase 6 release reads these snapshots and keeps that key when it updates a case. The release also reads the interim inline `instructions` format and rewrites it in the rollback-safe form. `tests/test_rollback_compat.py` runs the deployed `5f86028` backend from Git history against the same database: Phase 6 reads, completes a step, changes case status and creates a case, then this release reads every change and Phase 6 reads again. While rolled back, Phase 6 shows its own guidance text and records completion without new instruction text. The Phase 6 limits also return: it cannot create payment cases, or files, website and ransomware cases without a reported backup, because those step texts exceed its 120-character title limit. Replaying an in-flight request ID across versions can return a conflict instead of the original result.
## Local verification and build

Run in PowerShell from the repository root, with Python 3.14 and Node.js installed. The OSV command sends public PyPI pin names and versions only. The offline runtime and tests do not require this outbound check to start.

```powershell
python -m pip install -r .\requirements-local.txt
$env:PYTHONPATH = (Resolve-Path .\backend).Path
$env:CB_LIVE_AI = 'false'
python -B -X dev -W error -m unittest discover -s tests -v
python -B .\scripts\check-dependency-advisories.py
$env:SAM_CLI_TELEMETRY = '0'
sam validate --lint --template-file template.yaml --region ap-southeast-5
sam build --no-cached --template-file template.yaml
```

SAM CLI **1.174.1** creates the health and platform Lambda source packages. Verify the platform output includes `cyberbridge/platform/recovery_context.py` and excludes repository tests and local Pillow. The static payload is the contents of `frontend/` plus the release environment’s existing public `config.json` values. The static file hashes, template hash, source commit, and Lambda package tree digests in the audit release manifest are local provenance evidence. Check the actual CloudFront and Lambda artifact identities after a future approved release.

The optional browser runner in `examples/phase8-browser.cjs` uses installed Playwright Core and Chrome. It creates disposable synthetic data and forces live AI off. For Windows:

```powershell
npm install --prefix .\local-data\browser-qa --no-audit --no-fund playwright-core
$env:CB_PLAYWRIGHT_MODULE = (Resolve-Path .\local-data\browser-qa\node_modules\playwright-core).Path
$env:CB_CHROME = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
$env:CB_BROWSER_OUTPUT = Join-Path (Get-Location) '.local\phase8-screens'
node .\examples\phase8-browser.cjs
```

Use the [fixed Verify fixture](../examples/phase8-verify-evaluation.json) for language and negation checks. These fictional examples measure regression behavior with a fixed threshold. They cannot establish real-world fraud accuracy.

## Session and deployment boundaries

The app retains Cognito access tokens in memory only. Reloading or closing the tab clears the application session. Pressing **Sign in securely** starts a fresh PKCE flow. A valid hosted Cognito session may reduce sign-in friction. The classic hosted UI does not support the managed login silent-authorization option. [Cognito authorization endpoint](https://docs.aws.amazon.com/cognito/latest/developerguide/authorization-endpoint.html)

Live authenticated verification needs renewed sandbox SSO and two pre-existing invited fictional accounts. Check authorizer/IAM and deployed artifact hashes, then verify sign-in, refresh, logout, tenant boundaries, and an account-to-reassessment workflow. Bedrock, private evidence uploads and public target scanning remain outside this local release. Retention automation and redacted monitoring need a later infrastructure review.
