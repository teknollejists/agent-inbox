# Lab Credential & Maintenance Policy — {{PROJECT_NAME}}

## Credential Hygiene
- Permanent credential stores are **read-only**.
- Never print secrets, private keys, tokens, cookies, or passwords into logs, cards, commits, or handback messages.
- Store scoped temporary test fixtures outside version control and clean them up after use.

## Standing Maintenance Authority
- Agents may renew/recover fixture certificates, test logins, ephemeral sessions, tokens, and scoped lab provisioning config without asking.
- **Ask the operator** before deleting any existing lab configuration, persistent volume, or shared environment resource.

## Rate & Admission Limits in Lab Tests
- Enforce strict rate or body-admission limits only during tests that specifically verify those limits.
- For general lab/smoke/E2E runs, raise or disable scoped lab limits upfront in one pass (never alter production defaults).
