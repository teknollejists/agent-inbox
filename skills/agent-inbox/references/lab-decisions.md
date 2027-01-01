# Delegated lab decisions

This opt-in policy answers a project-level question before the lead pauses to
ask the operator. The watchdog checks a structured declaration. It cannot
inspect the actual remote effect, verify a backup, grant tool access, answer a
privileged prompt or execute an operation. Existing operator, repository,
sandbox and provider limits continue to apply.

## Operator setup

Run `agent-inbox-lab status` from the primary checkout to find the machine-local
policy path. After operator authorization, write a private JSON file at that
path. Use the absolute checkout path, one canonical lead and an exact list of
operations per lab target. Never configure production targets.

```json
{
  "version": 1,
  "repo": "/absolute/path/to/project",
  "lane": "lead",
  "targets": {
    "test-host": ["health-check", "rebuild", "restart", "redeploy"]
  }
}
```

The watchdog must include the lead and have at least event authority. Low and
moderate tiers require the Qwen provider. Moderate also requires a configured
frontier reviewer. The current watchdog uses its frontier interrupt reviewer.
Do not enable interrupt authority just for lab review. Check provider access,
data sharing and budget first. A reviewer sees the structured fields, including
target, resource and hashes. No terminal transcript accompanies lab reviews.

| Review | Eligible operations |
| --- | --- |
| Local rules | Health or parity check, isolated artifact build, single stateless restart, disposable harness reset, one post-repair smoke retry |
| Qwen | Disposable build-cache cleanup, supported empty future partition creation, bounded non-unique online index addition |
| Qwen and frontier | Reversible state-preserving redeploy or supported additive-only schema change with verified backup and rollback |
| Operator | Anything else, including mixed-effect migrators, backfills, compaction, tenant data, credentials, certificates, identities, existing config deletion, volume replacement, production or unclear effects |

## Lead workflow

1. Check the assignment, holds, lab target, candidate, side effects and applicable
   gates. Existing standing authorization stays in force. Never submit a denied
   operation, a pending human prompt or a request for a policy exception. Do not
   relabel or split a rejected operation to obtain an allow decision.
2. Run `agent-inbox-lab status`. Check the scope of the exact operation.
   Preserve preflight evidence with the card. Hash the exact action manifest
   including target, arguments, artifact digests and limits using SHA-256.
   Keep sensitive details out of the request. Use a unique local JSON plan.
   Every check is a factual attestation by the lead. Never copy example values
   without verification. This example shows the field names for a routine plan.

```json
{
  "operation": "health-check",
  "target": "test-host",
  "resource": "web",
  "candidate": "<full local Git commit>",
  "intent_sha256": "<64 lowercase hex digits>",
  "rollback": "none",
  "checks": {
    "lab_only": true,
    "within_assignment": true,
    "retry_budget": true,
    "no_protected_changes": true,
    "no_other_effects": true,
    "no_denial_or_pending_approval": true
  }
}
```

3. Low and moderate plans use `"rollback": "verified"` and require
   `preflight_passed`, `bounded` and `reversible` in checks. Moderate plans
   additionally require `backup_verified` and `rollback_verified`.
4. Run `agent-inbox-lab request --lane lead --plan FILE` with the configured
   lane. A preview only checks the plan shape and delegation list. The running
   watchdog checks new requests during its normal sleep, typically within two
   seconds. The client waits up to three minutes. Fail closed on any error.
5. Only a successful `delegated` result covers one immediate attempt within
   90 seconds. Match the intent digest and candidate. Recheck the target and all holds.
   The response is consumed once. The lead remains responsible for matching
   the actual action and recording its outcome. Stop on changed scope, failed
   checks, veto, uncertainty, expired decision or mandatory approval.
6. Review `.git/inbox-run/watchdog.jsonl` for the decision record. A denied
   review locks the same operation, target and resource for 20 minutes. In a 20-minute window the watchdog evaluates at most two decisions
   for a given boundary. The project limit is 24 decisions in that window. Post-repair retries are limited to one. Existing tighter retry
   budgets still apply. `agent-inbox-lab off` revokes future decisions.
