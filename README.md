# cyberbridge
AI-powered modular cybersecurity and resilience platform for nontechnical Malaysian SMEs. Built with Amazon Bedrock for AWS CendekiAwan 2026 by Team Beyond 404.

## Run locally

Use Python 3.14. Run the following in PowerShell from the repository root. The server listens on loopback and serves both the website and the local API. Pillow enables screenshot intake. The website demonstration uses OpenSSL from `PATH` or a standard Git for Windows installation to create a temporary certificate.

```powershell
python --version
python -m pip install -r .\requirements-local.txt
$env:CB_LIVE_AI = 'false'
Set-Location .\backend
python -B -m cyberbridge.dev_server --port 8000
```

Open [the local CyberBridge website](http://127.0.0.1:8000). Choose **Sign in** or **Open your workspace** and select **Meranti Studio** or **Selat Trading**. These synthetic accounts have separate workspaces and require no passwords. Use made-up business information. The local session expires after eight hours or a server restart. Sign back in to restore the same workspace. Business data is stored in `.local/cyberbridge.sqlite3` from the repository root. To use a separate database, add `--db C:\path\to\sandbox.sqlite3` to the launch command.

### Manual acceptance checklist

1. Open Home, How it works and Services. Switch themes and try opening the workspace on a narrow screen.
2. Sign in as **Meranti Studio** and complete the three onboarding steps. Select **Website** and enter `meranti.example` to see the adaptive website field. Email and cloud provider choices also create asset records.
3. Open **Digital Assets**. Add a device, edit its name, add a second device, then remove the second device.
4. In **Secure**, answer every topic shown. Select **No** for MFA and **Not sure** for backups. Save and check **Latest findings**, **Open actions** and **Assessment coverage** on the dashboard.
5. Open **Action Center**, set one action to **Done** and save. Reload the page and confirm that the status persists.
6. Open **Verify**, **Recover**, **AI Assistant**, **Activity & incidents** and **Settings**. In the Assistant, ask about business email and review the records cited in the answer. Switch to Bahasa Malaysia and read the built-in screenshot sample.
7. Sign out, sign in as **Selat Trading** and create a separate workspace. Check that its assets, findings and actions are independent of Meranti Studio's records.
8. Stop the server with `Ctrl+C`, restart it with the same database, and sign in as **Meranti Studio**. Confirm the assessment, assets and saved action status are still there.

### Secure walkthrough

1. In **Digital Assets**, edit your demo email service and mark it **Essential**. In **Secure → Assessment**, answer **No** for MFA, **Not sure** for backups and **Not applicable** for one other topic. Confirm the dashboard counts the unknown and not-applicable answers separately.
2. Under **Findings**, open the MFA finding. Review the affected asset, priority rationale, platform guidance and confirmation steps. Start work or report the item fixed. Check that **Action Center** shows the corresponding action state.
3. Under **Website check**, select **Before changes**, authorize the built-in check and run it. Repeat with **After changes**. Compare the redirect, CSP, HSTS and cookie observations. The TLS certificate is generated locally and neither run checks your registered website.
4. From the repository root, generate an example with `python .\examples\create_synthetic_capture.py .\.local\synthetic-mfa.png`. In **Screenshot evidence**, select **Multi-factor authentication**, attach the example to the MFA finding and confirm the redaction statement. Download the sanitized PNG and confirm the finding enters **Reassessment required**. Delete the screenshot and confirm the download disappears.
5. Run the questionnaire again with MFA answered **Yes**. Confirm **User-reported resolved** in **Findings** and **Improvement history**, with zero independently verified improvements. Answer **No** on a later run to reopen the same finding. Sign in as Selat Trading to confirm the screenshots, checks and findings stay in the original workspace.

### Verify and Recover walkthrough

1. Use the fictional Meranti Studio account. Register or select Google Workspace as an email asset, then answer **No** for MFA in Secure.
2. Open **Verify → Email or message**. Use the fictional sender `updates@relay.example`, claimed sender `supplier.example`, known domain `supplier.example`, subject `Synthetic urgent review`, and a short training note mentioning passwords and changed payment instructions. Select the email asset and save the review. Check the warning signs and confirm that no incident has been created.
3. In **Invoice comparison**, use fictional examples with supplier **Example Paperworks**, reference **DEMO-22**, previous **MYR 100.00** and new **MYR 155.20**. Use placeholder account digits `9000001234` and `8000006789`. Confirm both accounts are masked in the result and that the amount for review is the submitted MYR 155.20. Repeat the comparison with a new request and check the potential duplicate warning.
4. Review `https://supplier.example.other.example/review` using `supplier.example` as the separately known domain. The report identifies the hostname mismatch. The app never visits the address.
5. Reopen the message review and choose **Report exposure in Recover**. In this fictional scenario, select **Sign-in details were shared** and **Unexpected sign-in**, and confirm the report. Open the recovery checklist and confirm it links both the message warning and previous MFA finding. Mark one step done and check the shared Action Center.
6. From the incident, choose **Reassess in Secure**. Confirm the incident is selected, then answer **Yes** for MFA and save. The incident shows a linked Secure reassessment and the finding shows a self-reported resolution.
7. Reload the site and confirm saved history. Sign in as **Selat Trading** and check that Meranti Studio's investigations and incidents are unavailable. Sign back in as Meranti Studio and remove a saved investigation report. Linked incident history remains available.

## Phase 5 AI and browser testing

The Assistant provides bilingual offline guidance from authorized workspace records. A separate, disabled-by-default Bedrock pilot runs the Secure, Verify and Recover specialists and reads code-owned training screenshots. Authorize both the setup and each individual request before using the Bedrock pilot. The [Phase 5 architecture and test guide](docs/ai.md) includes the complete fictional walkthrough, exact live setup, cost envelopes, a security review and Kiro readiness. Use the [labelled synthetic evaluation dataset](examples/phase5-evaluation.json) to check results.

## Tests and AWS packaging

From the repository root, run the following in PowerShell. The automated suite includes Phase 1 tests, workspace behaviors and DynamoDB adapter tests with an injected fake client.

```powershell
$env:PYTHONPATH = (Resolve-Path .\backend).Path
python -B -X dev -W error -m unittest discover -s tests -v
```

The CI workflow runs the same suite, checks browser JavaScript syntax and verifies a test-free build for both Lambda packages. With AWS SAM CLI 1.174.1 available, perform the same infrastructure checks locally:

```powershell
$env:SAM_CLI_TELEMETRY = '0'
sam validate --lint --template-file template.yaml --region ap-southeast-5
sam build --no-cached --template-file template.yaml
```

## Dependencies and limits

- The local app uses Python 3.14, SQLite and a modern browser. Pillow handles local screenshot sanitization. Boto3 is optional for the live synthetic pilot, and OpenSSL supports the loopback demonstration. The frontend uses HTML, CSS and JavaScript without external assets or a build step.
- The production Lambda adapter uses Boto3 from the Lambda runtime and an optional DynamoDB table in `ap-southeast-5`. The Phase 6 template adds the invite-only Cognito sign-in, REST API, private S3 bucket and CloudFront hosting for an authenticated AWS beta. See [Phase 6 AWS beta](docs/aws-beta.md) for deployment, tester management and costs. Live AI stays disabled and production evidence upload is unavailable.
- Phase 2 supports one business membership per identity, up to 100 live assets, 500 asset-registration receipts and 100 assessments per workspace. Each stored workspace snapshot also has a 280,000-byte cap. The first limit reached applies.
- Website checks use two code-owned loopback profiles. Screenshot intake is development-only and accepts synthetic images. Verify compares structured entries and analyzes text and URL structure offline. Recover records a business-reported incident and checklist. The optional Bedrock pilot supports synthetic inputs. Document extraction and independent verification remain future integration work.

See [Phase 4 architecture and security review](docs/verify-recover.md) for Verify, Recover and the shared workflow. [Secure](docs/secure.md), [Phase 2 architecture](docs/platform.md), [Phase 1 decisions](docs/architecture.md) and [repository instructions](AGENTS.md) remain available.
