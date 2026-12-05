# cyberbridge
AI-powered modular cybersecurity and resilience platform for nontechnical Malaysian SMEs. Built with Amazon Bedrock for AWS CendekiAwan 2026 by Team Beyond 404.

## Run locally

Use Python 3.14 from the repository root. The backend and tests use the standard library. The demo runs with synthetic data and the mock AI provider by default.

```powershell
Set-Location backend
$env:CB_AI_PROVIDER = 'mock'
python -m unittest discover -s tests -v
python -m cyberbridge.demo
```

From the repository root, open `frontend/index.html` in a browser or serve it with `python -m http.server 8000 --bind 127.0.0.1 --directory frontend`. The page is a development shell. The demo prints each module's `not_implemented` status and confirms the AI response was simulated.

### Environment

| Variable | Default | Purpose |
| --- | --- | --- |
| `CB_AI_PROVIDER` | `mock` | Provider selection. `bedrock` requires a model identifier and a runtime client supplied in trusted code. |
| `CB_BEDROCK_REGION` | `ap-southeast-5` | Region for the Bedrock Runtime client when the integration is wired. |
| `CB_BEDROCK_MODEL_ID` | Unset | Approved model or inference profile supplied when Bedrock is selected. |

`.env.example` lists the supported variables. The application reads process environment variables directly. The local demo requires mock mode and exits with a configuration error if Bedrock is selected.

## What Phase 1 includes

| Area | Implemented | Future integration |
| --- | --- | --- |
| Backend | Business profiles, asset registry, context assembly, linked records and in-memory persistence | Identity, persistent membership and DynamoDB repository |
| Services | Versioned registry and runner with independent Secure, Verify and Recover entry points | Actual assessments, verification workflows and recovery guidance |
| AI | Deterministic mock and injectable Bedrock Runtime Converse adapter, tested with a fake client | Approved regional routing, IAM, runtime SDK wiring and model integration testing |
| Evidence | Business-scoped quarantine metadata and record references | File intake, content inspection, promotion, retention and deletion |
| Transport | Payload v2 Lambda handler for `GET /health` and a SAM template | Authenticated application routes and frontend hosting |

```text
CyberBridge/
├── backend/
│   ├── cyberbridge/
│   │   ├── core/       # Business scope, context, records, repository, module contracts
│   │   ├── services/   # Secure, Verify and Recover entry points
│   │   ├── ai/         # AI contract, mock and Bedrock Runtime adapter
│   │   └── *.py        # Composition, configuration, HTTP entry point and local demo
│   └── tests/          # Offline unit and contract tests
├── frontend/           # Static development shell
├── docs/               # Architecture decisions and integration requirements
├── template.yaml       # SAM application template
├── samconfig.toml      # Primary Region and stack name defaults
├── .env.example
└── AGENTS.md
```

## AWS template

`template.yaml` describes a health-only HTTP API and Lambda in the primary Region `ap-southeast-5`. The optional DynamoDB table stays disabled by default. The health function's role grants write access to its own log streams. To review the template locally when the SAM CLI is available, run `sam validate --lint --template-file template.yaml` from the repository root.

See [Architecture and integration requirements](docs/architecture.md) for decisions, security boundaries and the proposed next implementation step. See [AGENTS.md](AGENTS.md) for repository contribution rules.
