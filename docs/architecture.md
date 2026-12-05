# CyberBridge Phase 1 architecture

This document records the Phase 1 decisions and scope. See [Phase 2 architecture](platform.md) for the current website, onboarding, Secure assessment and storage implementation.

## Decisions

| Decision | Rationale and trade-off |
| --- | --- |
| Modular monolith | The backend uses one Python package and one deployment boundary. Secure, Verify and Recover each implement the same versioned contract. One composition file registers services. Changes to a service can stay inside its own module. |
| Python 3.14 and a static shell | Python runs on Lambda and keeps local development, domain validation and tests dependency-free. API Gateway HTTP API adapts to a small Lambda handler. HTML can evolve independently of backend service code. Choose a frontend toolchain once authenticated workflows are defined. |
| Tenant partition in DynamoDB | Model the business boundary with a partition key and record type and ID with a sort key. Until access patterns have been exercised, defer indexes and full persistence wiring. Use S3 for evidence bytes when upload requirements are defined. |
| AI as advice | An adapter translates a bounded advice request to Bedrock Converse. `mock` is the default, and no public route invokes any provider. Changing the inference profile or adding a provider leaves the core module contracts intact. |

[AWS Lambda Python runtime support](https://docs.aws.amazon.com/lambda/latest/dg/lambda-python.html) · [AWS SAM HTTP API event configuration](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-property-function-httpapi.html) · [Bedrock Converse API](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html)

## Request and data flow

1. A trusted caller supplies an authenticated actor ID, the requested business and a `ModuleRequest`. Phase 1 exercises this through a synthetic, local caller. The HTTP handler only serves health.
2. `BusinessAccess` checks the actor against the membership source before `BusinessSecurityContextEngine` reads the profile and the explicitly selected assets. The context contains only that business's profile and assets selected for the run.
3. `ModuleRegistry` resolves the module ID and contract version. `ModuleRunner` calls the selected module with the scoped context and an immutable map of bounded scalar parameters. Each module validates its own parameter names and values.
4. A `ModuleResult` carries status and proposed findings. The runner checks module attribution, the business, selected asset references and evidence links. The caller must explicitly save accepted records. The runner performs no writes.
5. The repository interface provides a scoped profile lookup and create, read and list operations for assets, evidence metadata, findings, incidents and actions. The local implementation checks links and uniqueness at write time, using a lock for concurrent writes. It is in-memory and resets between processes. Profile seeding is a trusted setup action.

Add a service by implementing `ServiceModule` with a `ModuleDescriptor`, validating its inputs and returning `ModuleResult`, then adding it to `build_registry()`. The runner supplies the same tenant and attribution checks for newly registered services. Phase 1 service implementations return `not_implemented` with no findings.

### Finding provenance

| Value | Meaning |
| --- | --- |
| `self_reported` | An attributed statement from the business or its representative. |
| `observed` | An attributed measurement or direct observation with an evidence reference. |
| `inferred` | An attributed conclusion based on available information and assumptions. |
| `independently_verified` | A claim confirmed through a separate, authorized workflow with supporting evidence and verifier attribution. Reserved in Phase 1. |

Records track a source reference and timestamp. Links to evidence metadata identify the associated material. Its safety, accuracy and independent verification each require a separate check. The local repository and module runner reject independently verified findings until the verification workflow exists. AI responses have a separate advice type, and the development mock is explicitly marked as simulated.

## Security boundaries and integration requirements

| Area | Phase 1 behavior | Requirement before live business use |
| --- | --- | --- |
| Identity and isolation | The in-memory directory authorizes explicit actor and business pairs. Writes and links are tenant-scoped. HTTP exposes a fixed health response only. | Choose an identity provider and tenant role model. Map verified JWT issuer and subject to an internal actor ID, resolve active membership on each tenant request, and test revocation and cross-tenant access at the HTTP and persistence layers. |
| DynamoDB | The template defines an optional on-demand table with point-in-time recovery. CloudFormation retains the table if the stack is deleted or the table is replaced. | Confirm the proposed `pk = BUSINESS#<business-id>` and `sk = PROFILE` or `<record-type>#<record-id>` access patterns. Use scoped queries and conditional creates, transactions where links and writes must be atomic, and define pagination and retry behavior. Scope IAM to necessary table actions. A shared application role still requires tenant enforcement in code. |
| Evidence and S3 | Only metadata exists. Phase 1 receives no file bytes and makes no storage or verification claims. | Bind server-issued uploads to an authorized business and generated object key. Use a private encrypted quarantine location, limit size, verify actual media type and scan content before any promotion. Define access, retention and deletion for both metadata and files. Treat any evidence sent to downstream systems as untrusted data. |
| Logging and credentials | The handler does not log requests. The template scopes Lambda log writes to its designated group. The Bedrock adapter returns fixed errors and suppresses raw SDK exceptions. All AI development paths use fixtures or fakes. | Set telemetry retention and record only allowlisted operational fields. Keep tokens, credentials, prompts, evidence and customer data out of logs. Use scoped runtime roles and review any provider-side logging. |
| AI and regional routing | The injected Converse adapter is tested with a fake client. The local app supplies no live client or Bedrock permissions. | Resolve residency rules and choose which data can be sent to which regions. For an approved integration, supply an AWS SDK client using `CB_BEDROCK_REGION`, the approved profile and an IAM role scoped to that profile and its approved destinations. Minimize input, isolate untrusted content, time out calls, and validate outputs before display or use as advice. |

The primary application Region is `ap-southeast-5`. For the Bedrock Runtime endpoint used by the adapter, AWS lists the Claude Haiku 4.5 global profile `global.anthropic.claude-haiku-4-5-20251001-v1:0` from Malaysia. That profile can route requests outside Malaysia. AWS lists neither in-Region nor geography-scoped inference for that model through Bedrock Runtime in Malaysia. The model, endpoint and region combination remains configurable. [AWS Claude Haiku 4.5 model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-haiku-4-5.html) · [AWS inference profile guidance](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-profiles-support.html)

## Open decisions

- Identity provider, business onboarding and tenant roles, including who can add members and approve findings.
- Persistent access patterns and tenancy requirements, including pagination, record updates, audit events and how deletion affects linked records.
- Evidence retention, acceptable file types, malware scanning, and what qualifies as independent verification.
- Region and data policy for AI, model and profile approval, and the budget and safety criteria for live verification of the adapter.
- Frontend hosting, localization for English and Malay, and user testing with Malaysian small businesses after the first authenticated workflow exists.

## Next implementation step

Build authenticated business onboarding and asset registration. Wire identity, tenant membership and the DynamoDB repository, then verify that two businesses cannot read, modify or link each other's records through the API. Use that path for a small, rule-based Secure self-assessment that records answers as `self_reported` and provides actions the business can review. Keep Bedrock and evidence upload behind their own integration decisions.
