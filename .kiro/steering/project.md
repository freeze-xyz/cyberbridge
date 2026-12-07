---
inclusion: always
---
# CyberBridge project rules

`AGENTS.md` and `docs/aws-beta.md` are the sources for these rules. Read them before changing code or infrastructure.

## Product and scope
- CyberBridge is a cybersecurity and resilience platform for nontechnical Malaysian SMEs (AWS CendekiAwan 2026, Team Beyond 404).
- Use fictional business data only in tests, demos and the beta. Never place real customer data, credentials, tokens, prompts or raw evidence in Git, logs or AI requests.
- Do not rebuild the application. Make additive, tested changes and keep Secure, Verify and Recover behavior at version 1.
- Findings keep their four explicit provenance values. Simulated or generated advice never sets a verification status.

## Modular architecture
- Keep `backend/` and `frontend/` separate. Shared records, validation and service contracts live in `backend/cyberbridge/core`. Services live in `backend/cyberbridge/services` and are registered in `application.py`.
- Keep the HTTP boundary in `backend/cyberbridge/platform` (`http.py` routing, `lambda_api.py` API Gateway adapter, `dynamo_store.py` and `sqlite_store.py` storage).
- Keep tests outside `backend/` so SAM packages only backend source.
- The frontend has no build step, no external assets, no telemetry and no inline scripts or styles. `auth.js` owns production sign-in, `app.js` owns the application.
- Local development uses the loopback server, SQLite, synthetic sign-in and mock AI. Production uses Lambda, DynamoDB and Cognito. Never mix the two paths. `/api/dev/*` must stay unreachable in Lambda.

## Security rules
- Obtain the actor only from the verified Cognito access-token claims that API Gateway supplies. Obtain the business from membership in DynamoDB. Never accept an actor or business from a client request, header or body.
- Guest access (`EnableGuestAccess`, default `false`) is the only exception to the Cognito rule. `/api/guest/*` resolves the actor from a server-issued random guest token whose SHA-256 hash and 8-hour expiry are stored in DynamoDB, and the business from that actor's membership. Guests get a fictional workspace each, never see member records and stay under the hourly session cap and the per-workspace and global Bedrock caps. See `docs/aws-beta.md`.
- Keep every read and write scoped to the caller's business at both the application and transaction layers. Preserve the membership and revision checks.
- Validate bounded JSON at the HTTP boundary. Return sanitized errors without stack traces.
- Cognito tokens stay in memory. Do not use `localStorage` or `sessionStorage` for them. The only exception is the guest token, kept per tab in `sessionStorage` (`cb-guest`) so a reload keeps the guest workspace. Never log any token.
- Treat evidence content as untrusted. Production evidence upload stays disabled until a quarantine and validation flow exists with private encrypted storage.
- Real workspace explanations are rule-based only. A model may receive only code-owned synthetic specialist scenarios (see `AGENTS.md`).
- Prepared, not active: the Vibe Security conversation (`/api/chat/*`, `docs/vibe-security.md`) may send redacted user text, coded business context and tool results to the approved model only when `EnableConversationAi=true` is separately approved, with per-turn consent. Pasted evidence stays outside the model. Keep it `false` until then and test only with injected providers.
- Live Bedrock stays disabled (`EnableSyntheticAi=false`). Do not invoke Bedrock, create model access or change the approved-model parameters without explicit approval. Keep tests on injected providers.
- Grant least-privilege IAM. No wildcard actions or resources, no IAM users, no long-lived access keys.

## AWS deployment restrictions
- Region `ap-southeast-5` only. AWS CLI profile `sandbox`. Pass `--profile sandbox --region ap-southeast-5` on every `aws` and `sam` command.
- Keep all infrastructure in the root `template.yaml`. Do not create or change resources by hand in the console.
- Use an API Gateway REST API (`AWS::Serverless::Api`). Do not use HttpApi or Lambda Function URLs. Keep Python 3.14 unless a sandbox restriction is found.
- Never create IAM users or access keys. Never print, store or ask for secrets. Never put credentials in the chat.
- Do not deploy, delete, push or change the `main` branch without the user's explicit approval. Delete only this project's own CloudFormation stack, and only when asked.
- Ask before any administrator-level install command. Do not install Python or Git again. Do not install GitHub CLI unless essential.
- Before each deployment run `sam validate --lint`, `sam build`, the full test suite and review the SAM change set.
- Pass every template parameter explicitly in `--parameter-overrides`. SAM keeps earlier values for parameters it is not given.
- Respect the sandbox budget (alerts at USD 10 and 14, freeze at USD 16). Add no resource that charges when idle (NAT Gateway, RDS, OpenSearch, load balancers, WAF) without approval.

## Verification
```powershell
$env:PYTHONPATH = (Resolve-Path .\backend).Path
python -B -X dev -W error -m unittest discover -s tests -v
node --check frontend/auth.js; node --check frontend/app.js
sam validate --lint --template-file template.yaml --region ap-southeast-5
sam build --no-cached --template-file template.yaml
```
Update `docs/aws-beta.md` when infrastructure or the sign-in flow changes.
