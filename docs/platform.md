# Phase 2 architecture

This document records Phase 2. [Phase 3 Secure architecture](secure.md) describes the adaptive questionnaire, development-only website demonstration and screenshot intake added later.

## Application flow

The static frontend serves public product information and an authenticated workspace. It calls the same JSON service from the loopback development server that a future production browser client can call through API Gateway. The frontend uses text escaping for stored values, same-origin requests and a Content Security Policy. Its only browser-local preference is the theme. The development session uses an opaque, HttpOnly, SameSite cookie and is valid for up to eight hours within one server process.

The local server binds to `127.0.0.1`, requires a loopback Host and matching Origin for writes, and validates JSON under a 32 KiB request cap. Synthetic sign-in issues server-side sessions for the two named demo users. This server cannot start in Lambda. Production has its own entry point and requires API Gateway JWT claims for the configured HTTPS issuer, audience and workspace authorization scope. It uses a stable hash of issuer and subject as the internal actor ID. The SAM template only creates the business API when those settings and a DynamoDB table are enabled in `ap-southeast-5`. API Gateway is the trusted authentication boundary. Keep direct Lambda invoke permissions restricted. Choose an issuer and hosting architecture that satisfy Malaysia data requirements before enabling the API. [API Gateway JWT authorizers](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-jwt-authorizer.html)

## Business persistence

`PersistentBusinessRepository` implements the Phase 1 business repository contract on top of `WorkspaceStore`. SQLite is the offline adapter. DynamoDB uses an actor-keyed membership item and a business-keyed, versioned workspace item. The membership is resolved from the authenticated actor for every workspace operation. Reads include an active membership check. DynamoDB reads the two items in a transaction, and writes use a membership condition and a revision check in the same transaction. SQLite uses equivalent transaction semantics. Conditional creates bind onboarding to one workspace per actor. Request IDs make repeated asset registration and assessment requests idempotent. Asset receipts remain after an asset is deleted so a late retry cannot recreate it. [DynamoDB transactions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transactions.html)

The snapshot keeps related records together for atomic assessment updates and is bounded at 280,000 UTF-8 bytes. It is suitable for this single-workspace application. A future multi-user deployment will need an account-to-business membership model, invitations and role administration. Move to per-record keys and scoped queries when access and growth patterns justify the added storage complexity. Asset records created before Phase 2 can omit the optional locator.

## Secure and provenance

The questionnaire has a separate version from the module contract. Secure receives a scoped Business Security Context and five validated answers. Explicit rules write findings for reported gaps and uncertainty and propose concrete actions. Findings carry the assessment ID, timestamp and `self_reported` provenance. Coverage counts answered topics. It is independent of findings and priorities. The dashboard compares the two most recent assessments for self-reported improvements. Action completion represents task tracking. Independent verification remains reserved for a future workflow with authenticated verifier attribution and inspected evidence.

Verify, Recover, website assessment, screenshot analysis, email and invoice verification and AI assistance have labeled interfaces. Evidence upload and live inference have no API routes. All social, website and platform identifiers supplied in onboarding are inventory descriptions. The service does not connect to, fetch or scan them. Static assets make no external browser requests.

## Production integration checks

- Configure and exercise a trusted Malaysia-approved issuer, test the real API Gateway JWT claim envelope and scope enforcement, and exercise the Phase 6 Cognito sign-in and CloudFront hosting in the sandbox (see `aws-beta.md`).
- Test the DynamoDB adapter against a dedicated Malaysia sandbox after deployment is authorized. Phase 2 tests exercise a fake client and validate and build both SAM functions locally. No cloud end-to-end validation was performed.
- Define production roles, audit event and retention policies, backup operations, membership revocation administration and incident intake before handling customer data.
- Keep evidence uploads behind an encrypted quarantine and content inspection workflow. Keep live Bedrock disabled until residency and approved model routing are decided.
