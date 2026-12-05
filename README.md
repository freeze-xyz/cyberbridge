# cyberbridge
AI-powered modular cybersecurity and resilience platform for nontechnical Malaysian SMEs. Built with Amazon Bedrock for AWS CendekiAwan 2026 by Team Beyond 404.

## Run locally

Use Python 3.14. Run the following in PowerShell from the repository root. The server listens on loopback and serves both the website and the local API. Pillow enables screenshot intake. The website demonstration uses OpenSSL from `PATH` or a standard Git for Windows installation to create a temporary certificate.

```powershell
python --version
python -m pip install -r .\requirements-local.txt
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
6. Open **Verify**, **Recover**, **AI Assistant**, **Activity & incidents** and **Settings**. Verify and Recover workflows and live AI are labelled in development.
7. Sign out, sign in as **Selat Trading** and create a separate workspace. Check that its assets, findings and actions are independent of Meranti Studio's records.
8. Stop the server with `Ctrl+C`, restart it with the same database, and sign in as **Meranti Studio**. Confirm the assessment, assets and saved action status are still there.

### Secure walkthrough

1. In **Digital Assets**, edit your demo email service and mark it **Essential**. In **Secure → Assessment**, answer **No** for MFA, **Not sure** for backups and **Not applicable** for one other topic. Confirm the dashboard counts the unknown and not-applicable answers separately.
2. Under **Findings**, open the MFA finding. Review the affected asset, priority rationale, platform guidance and confirmation steps. Start work or report the item fixed. Check that **Action Center** shows the corresponding action state.
3. Under **Website check**, select **Before changes**, authorize the built-in check and run it. Repeat with **After changes**. Compare the redirect, CSP, HSTS and cookie observations. The TLS certificate is generated locally and neither run checks your registered website.
4. From the repository root, generate an example with `python .\examples\create_synthetic_capture.py .\.local\synthetic-mfa.png`. In **Screenshot evidence**, select **Multi-factor authentication**, attach the example to the MFA finding and confirm the redaction statement. Download the sanitized PNG and confirm the finding enters **Reassessment required**. Delete the screenshot and confirm the download disappears.
5. Run the questionnaire again with MFA answered **Yes**. Confirm **User-reported resolved** in **Findings** and **Improvement history**, with zero independently verified improvements. Answer **No** on a later run to reopen the same finding. Sign in as Selat Trading to confirm the screenshots, checks and findings stay in the original workspace.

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

- The local app uses Python 3.14, SQLite and a modern browser. Pillow is the only installable application dependency and is used for local screenshot sanitization. OpenSSL is used only for the loopback demonstration. The frontend uses HTML, CSS and JavaScript without external assets or a build step.
- The production Lambda adapter uses Boto3 from the Lambda runtime and an optional DynamoDB table in `ap-southeast-5`. The template leaves the authenticated API disabled until an approved issuer, audience, workspace scope and the table are configured. SAM and DynamoDB do not host the static website. Production browser sign-in and hosting remain integration work.
- Phase 2 supports one business membership per identity, up to 100 live assets, 500 asset-registration receipts and 100 assessments per workspace. Each stored workspace snapshot also has a 280,000-byte cap. The first limit reached applies.
- Website checks are limited to the two code-owned loopback demonstration profiles. Screenshot intake is development-only and accepts synthetic images. Independent verification, recovery workflows and live AI requests are disabled. The adaptive questionnaire records answers and resulting findings as self-reported.

See [Phase 3 Secure architecture](docs/secure.md) for the demonstration, evidence, prioritization and integration boundaries. [Phase 2 architecture](docs/platform.md), [Phase 1 decisions](docs/architecture.md) and [repository instructions](AGENTS.md) remain available.
