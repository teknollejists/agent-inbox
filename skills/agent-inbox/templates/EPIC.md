# <EPIC-ID> — <Title>

- Status: todo|in-progress|review|done|blocked
- Owner: <coordinating agent/lane>
- Repos: <repo-a, repo-b, ...>
- Depends: <EPIC/task id(s) or —>

## Goal
<The cross-repo outcome. Why it needs more than one repo.>

## Seam / contract
<The shared interface these repos meet at, and where it is owned + versioned
(hub/contracts/...). If this epic changes the contract, say so and bump the version.>

## Children (per-repo tasks)
Each child is a normal task in its repo's `.agent-inbox/tasks/`, and names this epic.

| Child   | Repo       | Owner   | Status | Note                         |
|---------|------------|---------|--------|------------------------------|
| SRV-012 | repo-core  | agent-a | todo   | produce the API             |
| UI-034  | repo-web   | agent-b | todo   | consume it (depends SRV-012) |

## Acceptance
<The end-to-end behavior across repos that proves the epic is done — the integration
check, not just each repo's local tests.>

<!-- Append a report below when finishing; do not rewrite the sections above. -->

## Report (<coordinating agent>, <date>)
- **Children delivered:** <ids + which repos>
- **Contract:** <final version; any breaking change + how consumers migrated>
- **Integration check:** <the cross-repo test/behavior run + result>
- **Notes / deferred:** <follow-ups>
