# Phase 5 AI, verification and deployment readiness

## What you can test

The **AI Assistant** provides English and Bahasa Malaysia guidance on routine security questions. Offline routing uses bounded keywords, an optional specialist choice and the previous specialist as context. The Assistant resolves an optional asset or selected case through the authenticated business snapshot. It uses local records to point to earlier Secure findings, redacted Verify reports, reported Recover incidents and outstanding Action Center tasks. Its replies are read-only. Record changes still require the explicit business forms. Conversations are held in browser memory for the session.

The optional **Bedrock training exercises** run one of three specialist prompts. Secure prioritizes improving a reported control and reassessment. Verify recommends independently checking an altered invoice. Recover prioritizes containment and preserving evidence after reported account exposure. The companion multimodal workflow reads a visible ON/OFF label from a built-in screenshot. Bedrock selects from approved action codes or returns a tightly constrained image result. A deterministic coordinator controls routing, retrieval and record updates. Both inference formats use the same `AIProvider` abstraction.

| Source | Meaning |
| --- | --- |
| Observed | A deterministic operation recorded a specific fact from submitted evidence, such as a difference between two invoice fields. |
| Self-reported | A business supplied profile, assessment, action, asset or incident information. |
| AI interpretation | A metered Bedrock response passed the closed schema. Its scope is the named synthetic example. |
| Independently verified | A domain provenance reserved for a dedicated authorized verification workflow. This pilot cannot assign it. |
| Unknown | Screenshot pixels were unavailable to the model, a visible result was ambiguous, or it disagreed with the synthetic test label. |
| Known training sample | The offline exercise displayed a label from fixture data without model inference. |

## Architecture and security

- `platform/assistant.py` uses existing membership and the Business Security Context Engine. It takes bounded scoped context and filters deleted/expired investigation reports before displaying references. Record and asset IDs or user claims never enter the pilot payload. Conversation questions are validated, stay within the local workspace API and are never saved by the Assistant.
- `ai/guidance.py` and `ai/image_fixture.py` construct the only live inputs. They render controlled labels and require exact evidence IDs and supported fields. Unknown references, duplicate JSON keys, free-text fields, verification flags, unsupported model content and malformed usage are rejected. No model response has access to writes, tool calls or network scanning. An image label is never proof about a real account.
- `ai/pilot.py` requires explicit server-side routing and model approval plus affirmative consent on each browser request. It lazily constructs the Boto3 client with the normal SDK credential chain, Malaysia as source region, 3-second connection and 9-second read timeouts by default, a bounded output-token setting and one SDK transport attempt. Throttling, missing permissions, missing models and timeout errors never trigger a mock reply.
- The shared store reserves a unique attempt by scope and request ID before calling AWS. SQLite serializes attempts in a separate ledger. DynamoDB uses a consistent read, active membership check and transactional compare-and-swap. An interrupted, rejected or failed request keeps its reservation. Results showing a token overrun stop later requests. The small ledger records feature/status, reservation and available token counts and costs. It stores a hashed receipt and excludes prompts, outputs, credentials, screenshots and profile details. The cap applies to one database or table.
- Screenshot intake retains the Secure sanitizer, local scoped storage, bounded size, metadata removal and expiry. A saved screenshot opened in the Assistant yields **Unknown** and a Secure link without reading pixels into an inference adapter. Production intake stays disabled. Verify accepts entered invoice fields with prior-reference attestation. Invoice-image OCR and confirmation are future work.
- The website demonstration remains code-owned and loopback-only. Registered website hosts and submitted suspicious URLs cannot select any network destination. Verify reviews URLs structurally. Reports, evidence and action history preserve their existing tenant isolation and provenance.

## Windows launch and automated browser test

Use PowerShell from the repository root.

```powershell
python --version
python -m pip install -r .\requirements-local.txt
$env:CB_LIVE_AI = 'false'
Set-Location .\backend
python -B -m cyberbridge.dev_server --port 8000
```

Open [CyberBridge on loopback](http://127.0.0.1:8000). Sign in as Meranti Studio or Selat Trading using the synthetic local sign-in. The existing `.local\cyberbridge.sqlite3` workspace data carries forward. Use `--db` to create a separate fictional demo. Run the Python suite and SAM checks using the [repository instructions](../README.md#tests-and-aws-packaging).

For the optional browser test, use an installed Chrome and Node.js. It spins up a loopback server with an isolated temporary SQLite database and explicitly disables live AI. The browser dependency stays in the ignored `local-data` directory.

```powershell
npm install --prefix .\local-data\browser-qa --no-audit --no-fund playwright-core
$env:CB_PLAYWRIGHT_MODULE = (Resolve-Path .\local-data\browser-qa\node_modules\playwright-core).Path
$env:CB_CHROME = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
$env:CB_BROWSER_OUTPUT = Join-Path (Get-Location) '.local\phase-5-screenshots'
node .\examples\phase5-browser.cjs
```

## Manual end-to-end checklist

1. Start with a fresh fictional database. Sign in as **Meranti Studio** and use the [evaluation dataset](../examples/phase5-evaluation.json) for the company name, `meranti.example` and Google Workspace. Confirm that onboarding registers both assets.
2. Open **Secure** and answer **No** for MFA and **Yes** for the other adaptive questions. On the dashboard, confirm the reported gap and open actions. In the Assistant, ask the first English sample and check that the answer cites the workspace and offers Google-specific guidance.
3. In the Assistant, check two training screenshots. MFA shows **ON** and Cloud sharing shows **OFF**. The offline result reads **Known training sample**. For a saved local screenshot, use **Secure → Screenshot evidence → Open in Assistant → Check saved evidence**. Expect **Unknown** and a link to human review. Delete the saved image and confirm it can no longer be reviewed.
4. Save the dataset’s synthetic message in **Verify**, with Google Workspace selected. Check the domain mismatch and confirm no incident. Use **Explain in Assistant** and check for an observed warning with a link to the report. Optionally compare the two fictional invoices, attesting the previous reference. Confirm changed fields, masked accounts and no authenticity verdict.
5. Reopen the message and select **Report exposure in Recover**. Affirm that the fictional team shared sign-in details, observed an unexpected sign-in and has a trusted administrator. Confirm the recovery plan links both findings. Open **Explain in Assistant** and check the containment advice and open action references.
6. Mark the three case tasks complete and check **Action Center**. Use **Reassess in Secure**, keep the incident association, answer **Yes** for MFA and save. Confirm one linked reassessment and **User-reported resolved** in **Secure → Improvement history**. Reload the site and inspect the updated dashboard and timeline.
7. Sign out and open **Selat Trading**. Check that Meranti’s records are unavailable and the chat is empty. Use a narrow viewport, switch to dark mode, select **Bahasa Malaysia**, and ask the invoice question from the dataset. Confirm the Malay reply and readable layout.
8. Try the adversarial cases using the injected-provider tests. A forged evidence identifier, fabricated verification flag or mismatched screenshot result never becomes a finding. Verify that unanswered requests have an explicit failure state.

## Authorized live Bedrock pilot

AWS lists Claude Haiku 4.5 with image input and Converse on Bedrock Runtime. From `ap-southeast-5` this model uses global inference, which can process data outside Malaysia. Review the current source and routing policy before authorizing it. [AWS model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-haiku-4-5.html) · [Boto3 Converse](https://docs.aws.amazon.com/boto3/latest/reference/services/bedrock-runtime/client/converse.html)

Only run these commands after the account owner has authorized paid invocations, routing, the exact model and the test budget. The administrator should approve a temporary IAM Identity Center role with only `bedrock:InvokeModel` for the exact regional inference profile, regional foundation model and regionless global foundation model. Apply the AWS policy’s request-region and inference-profile conditions. Confirm SCPs and organization data policy permit the same routing. Never paste credentials into application forms or configuration files. [AWS global inference IAM examples](https://docs.aws.amazon.com/bedrock/latest/userguide/global-cross-region-inference.html) · [AWS CLI SSO setup](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html) · [Boto3 credential chain](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html)

Use a new PowerShell session from the repository root and an approved temporary SSO profile. Run the configure command once if the profile does not exist. Keep using the same synthetic pilot database to preserve the reservation cap across restarts.

```powershell
python -m pip install -r .\requirements-local.txt -r .\requirements-bedrock.txt
aws configure sso --profile cyberbridge-pilot
aws sso login --profile cyberbridge-pilot
$env:AWS_PROFILE = 'cyberbridge-pilot'
$env:AWS_EC2_METADATA_DISABLED = 'true'
$env:CB_BEDROCK_REGION = 'ap-southeast-5'
$env:CB_BEDROCK_MODEL_ID = 'global.anthropic.claude-haiku-4-5-20251001-v1:0'
$env:CB_AI_APPROVED_MODEL = $env:CB_BEDROCK_MODEL_ID
$env:CB_AI_ROUTING_APPROVAL = 'global-synthetic-only'
$env:CB_AI_MAX_REQUESTS = '5'
$env:CB_AI_BUDGET_MICRO_USD = '50000'
$env:CB_AI_MAX_OUTPUT = '256'
$env:CB_AI_CONNECT_TIMEOUT = '3'
$env:CB_AI_READ_TIMEOUT = '9'
$env:CB_AI_INPUT_RATE = '1'
$env:CB_AI_OUTPUT_RATE = '5'
$env:CB_LIVE_AI = 'true'
$pilotDatabase = Join-Path (Get-Location) '.local\bedrock-pilot.sqlite3'
Set-Location .\backend
python -B -m cyberbridge.dev_server --port 8000 --db $pilotDatabase
```

Onboard an entirely fictional profile. In the Assistant, consent to and run the Secure, Verify and Recover training exercises once each. In **Screenshot review**, select MFA and then Cloud sharing. Explicitly consent and use **Run with Bedrock** once for each. Check the references, provenance, expected values and observed token usage. A rejected, failed or interrupted attempt uses one slot. Stop after five attempts or sooner if the app reaches the estimated budget. Press `Ctrl+C` to stop the server and set `$env:CB_LIVE_AI = 'false'` before a normal restart. Do not replace the database during the pilot.

The default reference rates are USD 1 per million input tokens and USD 5 per million output tokens. Compare them with AWS pricing for the approved model, route and account before enabling the pilot. Enter a conservative USD-per-million rate rounded up as an integer in each rate variable if needed. Rates for a different model must be set explicitly. [Anthropic model reference pricing](https://platform.claude.com/docs/en/about-claude/pricing) · [Amazon Bedrock pricing](https://aws.amazon.com/bedrock/pricing/)

| Workflow | Default reservation inputs / outputs | Estimated reservation |
| --- | ---: | ---: |
| Secure specialist | 4,096 / 256 | USD 0.005376 |
| Verify specialist | 4,096 / 256 | USD 0.005376 |
| Recover specialist | 4,096 / 256 | USD 0.005376 |
| Screenshot interpretation | 6,144 / 256 | USD 0.007424 |
| Three text and two image attempts | 24,576 / 1,280 | USD 0.030976 |

The five-image envelope is USD 0.037120 at the default reference rates. The application stops scheduling calls at its estimated USD 0.05 ceiling or the five-attempt cap. AWS meters charges separately. Unknown metering leaves the reservation in place. Output limits are enforced in the Converse request. Input reservations are conservative estimates for fixed fixtures because token counting differs by model and endpoint. The estimate excludes taxes and other AWS services. [Bedrock token-counting support](https://docs.aws.amazon.com/bedrock/latest/userguide/count-tokens.html)

## Remaining AWS requirements and limitations

- The repository contains the Python 3.14 SAM template. Static hosting, a browser sign-in flow for the approved JWT provider, maintenance of business memberships, dev/staging separation, monitoring and operational retention policies still need deployment work. Validate API Gateway and DynamoDB behavior in the target account before inviting real businesses.
- The Lambda role has no Bedrock permission by default. A future pilot requires approved SAM parameters `EnableSyntheticAi=true`, `AiFoundationModel=anthropic.claude-haiku-4-5-20251001-v1:0` and reviewed rates. The opt-in policy scopes `InvokeModel` to the exact global profile and model resources with the request context conditions. Review the runtime SDK and target-account model access and configure account-level budgets and payload logging policy before invoking. No AWS resources were deployed and no paid inference was executed while implementing this phase.
- Production evidence needs a private encrypted quarantine and delivery path with restrictive bucket access, independent content checks, retention lifecycle and access audit before upload is exposed. Processing real business content with any model needs a separate routing and data policy. Invoice-image extraction requires a file intake and confirmation workflow. Public website egress and independent verification remain deliberately unimplemented.
- Offline conversation supports routine security intents and deterministic recommendations. It does not use a general language model or retain a transcript. The training model can interpret one code-owned screenshot at a time. Screens not covered by the fixtures need human review.

## Kiro integration readiness

- [x] Repository instructions, module boundaries, evidence rules and local test commands are documented.
- [x] Tests run with the existing offline fakes and the browser runner disables Bedrock. The optional pilot uses a separately approved account role.
- [x] The labelled evaluation dataset, closed response schemas and read-only Assistant give future specs measurable acceptance criteria.
- [ ] Add Kiro project steering for product, stack, scope and verification when the team starts using Kiro. Reference `AGENTS.md` and this guide as the sources for security rules. Keep any hook limited to offline checks and avoid wiring deployments or inference to a file event. [Kiro steering documentation](https://kiro.dev/docs/steering/)
