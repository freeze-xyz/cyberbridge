# CyberBridge repository instructions

- Check the current branch and working tree before editing. Develop on a branch separate from `main`.
- Keep the backend and frontend separate. Put shared records, validation and service contracts under `backend/cyberbridge/core`. Implement individual Secure, Verify and Recover services under `backend/cyberbridge/services` and register them in `application.py`.
- Keep module input validation domain-specific after the shared envelope is validated. Preserve version 1 behavior when extending the contract and test any intentional contract changes.
- Obtain actor identity from a trusted authentication boundary and business scope from authoritative membership. Scope reads, writes, lookups and record links to that business. Keep the core repository and scope objects internal.
- Keep the four finding provenance values explicit. Attribute every finding to a source and require evidence references for observations and independent verification. Reserve independent verification for a dedicated, authorized workflow with recorded verifier and method. Simulated or generated advice cannot establish a security finding.
- Treat evidence content and labels as untrusted. Keep raw evidence outside application logs, AI requests and Git. Do not execute or directly render uploaded content. Add any upload handling behind a quarantine and validation flow.
- Use synthetic data, a mock AI provider and injected fakes for local development and tests. Keep credentials, prompts, raw exceptions, identity tokens and customer data out of logs and tracked files.
- Use role-based credentials and scope future IAM permissions to the resources and actions required. Provision resources or invoke a paid model only when explicitly authorized for the task.
- Run `python -m unittest discover -s tests -v` from `backend/` after changing a contract. Exercise the local demo with `python -m cyberbridge.demo`. Update `docs/architecture.md` when implementation boundaries or architecture decisions change.
