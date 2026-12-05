# cyberbridge
AI-powered modular cybersecurity and resilience platform for nontechnical Malaysian SMEs. Built with Amazon Bedrock for AWS CendekiAwan 2026 by Team Beyond 404.

## Run locally

Use Python 3.14. Run the following in PowerShell from the repository root. The server listens on loopback and serves both the website and the local API.

```powershell
python --version
Set-Location .\backend
python -B -m cyberbridge.dev_server --port 8000
```

Open [the local CyberBridge website](http://127.0.0.1:8000). Choose **Sign in** or **Open your workspace** and select **Meranti Studio** or **Selat Trading**. These synthetic accounts have separate workspaces and require no passwords. Use made-up business information. The local session expires after eight hours or a server restart. Sign back in to restore the same workspace. Business data is stored in `.local/cyberbridge.sqlite3` from the repository root. To use a separate database, add `--db C:\path\to\sandbox.sqlite3` to the launch command.

### Manual acceptance checklist

1. Open Home, How it works and Services. Switch themes and try opening the workspace on a narrow screen.
2. Sign in as **Meranti Studio** and complete the three onboarding steps. Select **Website** and enter `meranti.example` to see the adaptive website field. Email and cloud provider choices also create asset records.
3. Open **Digital Assets**. Add a device, edit its name, add a second device, then remove the second device.
4. In **Secure**, answer all five questions. Select **No** for MFA and **Not sure** for backups. Save and check **Latest findings**, **Open actions** and **Assessment coverage** on the dashboard.
5. Open **Action Center**, set one action to **Done** and save. Reload the page and confirm that the status persists.
6. Open **Verify**, **Recover**, **AI Assistant**, **Activity & incidents** and **Settings**. Verify and Recover workflows, AI and evidence intake are labelled in development.
7. Sign out, sign in as **Selat Trading** and create a separate workspace. Check that its assets, findings and actions are independent of Meranti Studio's records.
8. Stop the server with `Ctrl+C`, restart it with the same database, and sign in as **Meranti Studio**. Confirm the assessment, assets and saved action status are still there.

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

- The complete local app requires Python 3.14 and a modern browser. The frontend uses HTML, CSS and JavaScript without external assets or a build step. SQLite ships with Python.
- The production Lambda adapter uses Boto3 from the Lambda runtime and an optional DynamoDB table in `ap-southeast-5`. The template leaves the authenticated API disabled until an approved issuer, audience, workspace scope and the table are configured. SAM and DynamoDB do not host the static website. Production browser sign-in and hosting remain integration work.
- Phase 2 supports one business membership per identity, up to 100 live assets, 500 asset-registration receipts and 100 assessments per workspace. Each stored workspace snapshot also has a 280,000-byte cap. The first limit reached applies.
- Evidence intake, website scanning, independent verification, recovery workflows and live AI requests are disabled. The Secure questionnaire uses local rules. It records assessments and resulting findings as self-reported.

See [Phase 2 architecture](docs/platform.md) for contracts, security boundaries and production integration work. [Phase 1 decisions](docs/architecture.md) and [repository instructions](AGENTS.md) remain available.
