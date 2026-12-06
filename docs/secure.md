# Phase 3 Secure architecture

See [Phase 4 architecture](verify-recover.md) for investigation and incident references and the Recover-to-Secure reassessment link.

## Questionnaire and risk rules

The core module contract remains version 1. Secure declares questionnaire version 2 and uses the same Business Security Context Engine to resolve the business and selected assets. Six topics apply to every business. Cloud sharing and website administration are included when onboarding or a registered asset makes them relevant. The assessment stores all four answer choices. Only **No** creates a new self-reported finding. **Not sure** and **Not applicable** are stored separately, and unresolved prior findings require reassessment if the latest answer leaves the control unknown or outside scope.

A reported gap on an essential asset is high priority for time-sensitive sign-in, account ownership and backup controls. Reported customer-data gaps in healthcare or wellness are high priority because the data can be particularly sensitive. Other reported gaps are medium priority. The recommendation order moves outstanding prerequisites ahead of dependent work, then favors urgency. Within the same priority, items with retained supporting evidence come first, followed by shorter setup or review. Evidence availability changes the review order, never the provenance. Costs are described qualitatively. The product calculates no risk score or financial loss estimate.

Each adaptive topic has a stable finding ID and action ID in the business scope. A new assessment preserves the response history and reuses the finding and action for that topic. Retried request IDs cannot create duplicate results. Status changes append a timeline entry. A positive answer or explicit report of completion can mark an issue **User-reported resolved**. Later negative answers can reopen it. Updated evidence requests reassessment. The public update contract has no **Verified resolved** transition. A future independent verification workflow needs a scoped verifier, repeatable method and auditable supporting evidence.

Remediation stays deterministic and never changes an external account. Platform-specific guidance uses [Google Workspace MFA](https://knowledge.workspace.google.com/admin/security/deploy-2-step-verification), [Microsoft 365 MFA](https://learn.microsoft.com/en-us/microsoft-365/admin/security-and-compliance/set-up-multi-factor-authentication), [Google Drive sharing](https://knowledge.workspace.google.com/admin/drive/manage-external-sharing-for-your-organization), and [SharePoint sharing](https://learn.microsoft.com/en-us/sharepoint/turn-external-sharing-on-or-off) documentation.

## Website demonstration boundaries

The local development server starts a pair of HTTP/TLS fixtures bound to `127.0.0.1`. Both sockets and their ports come from the application. The request body accepts a fixed before/after profile, request ID and affirmative authorization. It accepts no URL, hostname, port or registered asset ID. The client dials only the code-owned fixture ports using the literal loopback address, without DNS-based destination selection or proxy handling. Every redirect is compared to the expected fixture URL and is never followed. Private, reserved and public hosts supplied by a user cannot select a target.

The check sends one HEAD request to each fixture, with timeouts, a header budget, bounded concurrency and a process-wide request-rate cap. It reads no response body and stores no raw header, cookie, certificate or banner values. The temporary local certificate is trusted only by the demo client. Its private material is loaded into memory and the temporary files are removed. Results are observations for one endpoint and response. Missing headers and version-like banners are reasons to review configuration, never proof of exploitation. The production API exposes no enabled website probe, and the fixture history never creates a business finding or a verified resolution.

## Screenshot handling

The local server accepts synthetic PNG or JPEG captures after explicit redaction confirmation. Categories guide users toward a specific setting and away from identities, secret values and customer data. Input accepts up to 2 MiB and four megapixels. Pillow validates the file structure and re-encodes one frame into a fresh RGB PNG. Resized output is limited to 512 KiB. Original images and metadata are discarded. Metadata removal cannot remove sensitive information drawn into image pixels.

Sanitized PNGs live in a scoped SQLite table, separate from the versioned business snapshot. Upload and deletion use the same transaction as metadata and reference changes. Each workspace can retain up to 12 screenshots at a time. Download requires active membership and an unexpired record and uses a fixed attachment filename with `nosniff`. Blobs expire after seven days. The service prunes at startup, during normal operation and before evidence reads. SQLite secure deletion is enabled, but backups and external file copies must be managed separately. The category, normalized image digest, timestamps and identifiers remain as history markers. Screenshot attachments are user-submitted evidence and do not independently establish what a real account enforces.

## Bedrock integration requirements

Phase 5 adds [a scoped Assistant and a synthetic screenshot pilot](ai.md). The description below records the original Phase 3 adapter. Production uploads remain gated and the pilot cannot receive saved evidence.

The image adapter prepares a bounded Converse request and parses visible observations with a screen region, uncertainty and evidence ID. Candidate results remain inferred and require review. The example in the interface is synthetic and independent of any submitted image. There is no invocation route or Bedrock IAM change. [Bedrock Converse reference](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html)

Before enabling live analysis, approve a Malaysia-compatible routing and retention policy, choose an approved model and profile, implement private encrypted media storage and quarantine, bind an authenticated review workflow to scoped evidence, and evaluate model output and image prompt-injection behavior with synthetic fixtures. Keep independent verification separate from model suggestions. Production screenshot intake and public website egress require separate design and authorization. Phase 3 does not deploy resources or call paid AI services.
