# Lab Smoke Gate — {{PROJECT_NAME}}

Apply this gate before marking a card `done` when it touches authentication/authorization, database schema or migrations, wire/API framing, installers/services, or core service startup.

## Exact-SHA Parity Preflight
- Verify every running lab component reports the exact candidate commit SHA before starting browser/UI/E2E automation.
- Verify test/client certificates and sessions have enough remaining lifetime (`NotAfter > 2h`) before running the suite.

## Retry Cap (2 attempts / 20 min)
- Cap retries on the same live failure boundary at **2 attempts or 20 minutes**, whichever comes first.
- When capped, stop retrying and dump: component hashes/SHAs, cert/session expiry, relevant service log hit (yes/no), and HTTP/exit status.

## Diagnosis & Evidence
- Diagnose live sign-in, connectivity, and harness failures from real service logs — never sign in manually or mark `Blocked`/`Unverified` without diagnosing.
- Synthetic fixtures or CI alone never satisfy a live smoke requirement.
- Missing live receipts get one consolidated `changes-requested` checklist.
