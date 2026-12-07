# Phase 6: authenticated AWS beta

This guide covers an invite-only beta in the AWS sandbox in `ap-southeast-5` with fictional business data. Live Bedrock stays disabled. Nothing here deploys by itself. `scripts/deploy-beta.ps1` prints commands unless you add `-Execute`.

## Architecture

```text
Browser ──HTTPS──> CloudFront ──(default)──> private S3 bucket (Origin Access Control)
   │                   └──(/api/*, no cache)──> API Gateway REST API ──> Lambda ──> DynamoDB
   └──PKCE redirect──> Cognito hosted sign-in (invite-only user pool)
```

| Concern | Decision |
|---|---|
| Sign-in | Cognito user pool with `AllowAdminCreateUserOnly`. Authorization code flow with PKCE, no client secret, optional TOTP MFA. One custom scope, `cyberbridge/workspace`. |
| Tokens | The browser keeps the access token in memory only (one hour at most). Reloading or closing a tab clears its workspace session. Choose **Sign in securely** to start a new PKCE authorization. Cognito may reuse an available hosted session. Logout clears memory and ends the Cognito session. No refresh token is stored or used. |
| API | REST API, regional, Cognito authorizer that requires an access token with the workspace scope. Stage throttle 10 requests per second, burst 20. `GET /health` is public. `/api/guest/*` is public at the gateway and returns 404 unless `EnableGuestAccess=true` (see Guest access). |
| Lambda | `lambda_api` accepts REST (payload 1.0) and HTTP API (2.0) events. It requires `token_use=access`, the issuer, the app client ID and the scope. It reads the identity only from authorizer claims, never from headers or the body. `exp` is checked again when it can be read. |
| Tenant isolation | Actor = SHA-256 of issuer and subject. The business comes from the DynamoDB membership, re-checked inside each transaction with a revision condition. |
| Membership | Created transactionally when an invited user completes onboarding, so every tester has exactly one workspace. Revoke with `scripts/manage-tester.ps1 -Revoke`. It sets the membership inactive, which takes effect on the next request, and disables the Cognito user. |
| Hosting | Private S3 bucket (all four Block Public Access settings, SSE-S3, TLS-only policy). CloudFront reads it through Origin Access Control. `/api/*` uses `CachingDisabled` and forwards `Authorization`, so nothing authenticated is cached. A response headers policy adds a strict CSP, HSTS and frame denial. |
| Protected images and downloads | The browser fetches them with the bearer token and shows a short-lived blob URL. No bare links to protected endpoints remain. |
| Mode separation | A site is in production mode only when `/config.json` is valid. The local server never serves that file. Lambda has no `/api/dev/*` path. |
| AI | `EnableSyntheticAi=false`. The Lambda role has no Bedrock permission. |
| Evidence upload | Disabled in production. The storage layer returns 404 until a private, encrypted quarantine flow exists. |
| Logs | Lambda log groups keep 14 days. API access logging is left off because it needs an account-level CloudWatch role for API Gateway. |

## Parameters

| Parameter | Beta value |
|---|---|
| `SiteDomain` | Empty on the first deployment. Then the `SiteDomain` output, so Cognito accepts the redirect. |
| `EnableSyntheticAi` | `false` |
| `AiFoundationModel` | Not set |
| `AiInputRate`, `AiOutputRate` | `1`, `5` (unused while AI is off) |

Use a stack name that is lowercase and does not contain `aws`, `amazon` or `cognito`. It names the Cognito sign-in domain `<stack>-<account id>`. The default is `cyberbridge-beta`.

## Deployment sequence

Run these from the repository root. Review each SAM change set before you accept it.

```powershell
# 1. Confirm tools and the sandbox account (replace with your lease Account ID).
aws --version; sam --version
aws sso login --profile sandbox
aws sts get-caller-identity --profile sandbox --query Account --output text

# 2. Local checks.
$env:PYTHONPATH = (Resolve-Path .\backend).Path
python -B -X dev -W error -m unittest discover -s tests -v
sam validate --lint --template-file template.yaml --region ap-southeast-5
sam build --no-cached --template-file template.yaml

# 3. Preview, then run the guided deployment. It deploys twice and uploads the site.
.\scripts\deploy-beta.ps1
.\scripts\deploy-beta.ps1 -Execute
```

The script runs the equivalent of:

```powershell
sam deploy --stack-name cyberbridge-beta --region ap-southeast-5 --profile sandbox --capabilities CAPABILITY_IAM --resolve-s3 --no-fail-on-empty-changeset --parameter-overrides EnableSyntheticAi=false AiInputRate=1 AiOutputRate=5
# Read the SiteDomain output, then deploy again so Cognito accepts the redirect:
sam deploy --stack-name cyberbridge-beta --region ap-southeast-5 --profile sandbox --capabilities CAPABILITY_IAM --resolve-s3 --no-fail-on-empty-changeset --parameter-overrides SiteDomain=<SiteDomain> EnableSyntheticAi=false AiInputRate=1 AiOutputRate=5
aws s3 sync frontend/ s3://<SiteBucketName>/ --delete --exclude config.json --cache-control no-cache --profile sandbox --region ap-southeast-5
aws s3 cp <config.json> s3://<SiteBucketName>/config.json --content-type application/json --cache-control no-cache --profile sandbox --region ap-southeast-5
aws cloudfront create-invalidation --distribution-id <DistributionId> --paths "/*" --profile sandbox
```

`config.json` holds public values only: `{"mode":"production","cognitoDomain":…,"clientId":…,"scope":"cyberbridge/workspace"}`.

### Invite and remove testers

```powershell
.\scripts\manage-tester.ps1 -Email tester@example.com -Execute            # invite (Cognito emails a temporary password)
.\scripts\manage-tester.ps1 -Email tester@example.com -Revoke -Execute    # revoke
```

### Beta checks after deployment

1. Open `SiteUrl`. Confirm the padlock and that **Sign in securely** appears.
2. `GET <SiteUrl>api/session` without a token returns 401. The script checks this.
3. Sign in as an invited tester, change the temporary password and complete onboarding with fictional data.
4. Sign in as a second tester. Confirm that the first tester's assets, findings and incidents are not visible.
5. Open the Assistant. Confirm that live AI is disabled and the training image loads.
6. Sign out. Confirm that Back no longer shows the workspace and that `/api/workspace` returns 401.
7. Revoke one tester and confirm that the same browser session loses access.

### Cleanup

`sam delete --stack-name cyberbridge-beta --region ap-southeast-5 --profile sandbox` removes the stack after the bucket is empty (`aws s3 rm s3://<SiteBucketName> --recursive`). The DynamoDB table has `DeletionPolicy: Retain`. Export what you need, then delete the table on purpose. Do this only for this project's own stack.

## Guest access (competition demo)

`EnableGuestAccess=true` lets visitors use CyberBridge without signing in. Cognito accounts and `#sign-in` keep working unchanged.

| Concern | Decision |
|---|---|
| Session | `POST /api/guest/session` returns a 256-bit random token. DynamoDB stores only its SHA-256 hash (`GUEST#<hash>`, `SESSION`) with an 8-hour expiry. Requests send it in `x-cyberbridge-guest`. |
| Identity and isolation | Each token maps to a `guest-<random>` actor and one auto-onboarded fictional "Guest demo business". Membership and revision checks are the same as for members, so a guest can reach only its own workspace. Guest routes reject Cognito paths and `/api/guest/dev/*`. |
| Abuse limits | At most `GuestSessionsPerHour` (default 60) new sessions per hour, counted transactionally in `SYSTEM#GUEST`. Over the cap returns 429. The stage throttle (10 per second, burst 20) still applies. |
| Bedrock | Guests may run the synthetic scenarios with per-request consent. `AiMaxPerWorkspace` caps attempts per workspace (0 turns the cap off). The global `AiMaxRequests` and `AiBudgetMicroUsd` caps still apply. |
| Browser | The guest token stays in `sessionStorage` for the tab, so a reload keeps the workspace. Sign out discards it and starts a new guest workspace. Cognito tokens stay in memory. |
| Known limitation | Guest workspaces are not deleted automatically. Expired sessions stop working, and their data stays in the table. |

Turn it off by deploying with `EnableGuestAccess=false`. The route then returns 404.

## Cost estimate

These are planning estimates and not AWS price-list lookups. Assumptions: 10 testers, about 20,000 API requests a month, under 1 GB of data, under 5 GB of CloudFront traffic.

| Service | Monthly estimate |
|---|---|
| CloudFront (PriceClass_100) and S3 | $0 to $1 |
| Cognito (free tier covers the first 10,000 monthly active users) | $0 |
| API Gateway REST, Lambda | $0 to $0.50 |
| DynamoDB on demand with point-in-time recovery | Under $0.50 |
| CloudWatch Logs | Under $0.50 |
| **Total** | **About $0 to $3** |

Nothing in the stack charges per hour while idle. Bedrock costs $0 with AI disabled. Check the real spend on your sandbox lease page. Alerts arrive at USD 10 and 14, and the account freezes at USD 16.

## Known risks to confirm on the first deployment

- **Cognito hosted sign-in in ap-southeast-5.** The template requests the classic hosted UI (`ManagedLoginVersion: 1`). If CloudFormation rejects it or the region lacks hosted sign-in, the first deployment stops and nothing else changes.
- **Python 3.14 on Lambda in the sandbox.** Keep `python3.14` unless CloudFormation or the SCP rejects it. Then switch both functions to `python3.13` and rerun the tests.
- **Cognito email delivery.** The default sender allows about 50 emails a day, enough for a small beta.
- **Shared sign-in domain prefix.** Domain prefixes are global within a region. A taken prefix needs a different stack name.
- **REST API claims.** The adapter expects `token_use`, `scope`, `client_id`, `iss` and `sub` as strings in `requestContext.authorizer.claims`. Unit tests cover this shape. Confirm it with one real sign-in.
- **Static site visibility.** The page shell is public at its CloudFront URL. It holds no data. Every business record needs a valid token and an active membership.
