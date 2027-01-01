# <ID> — <Title>

- Priority: P0|P1|P2
- Status: todo
- Owner: <agent/lane or auto>
- Depends: <ID(s) or none>
<!-- Optional graph links. Use plain card IDs. Soft dependencies allow a parallel start.
- Soft-Depends: <IDs>
- Parent: <ID>
- Related: <IDs>
- Conflicts-With: <IDs>
- Supersedes: <ID>
-->
<!-- Optional for .agent-inbox/router.json lanes:
- Complexity: small|medium|large
- Files: <comma-separated repo-relative file paths>
-->

## Scope
<What to build. Reference the contract/spec section if this task meets another lane at an
interface. Be concrete about behavior.>

## Acceptance
<The checks that must pass before this is done — exact build/test/lint commands, and the
observable behavior that proves it works.>

<!-- Append a report below when finishing; do not rewrite the sections above. -->

## Report (<agent>, <date>)
- **Files:** <what changed>
- **Approach:** <key decisions; anything non-obvious for the next reader>
- **Build/test:** <exact gates run + result — this is the evidence the other lane trusts>
- **Notes / deferred:** <follow-ups, known gaps, contract amendments, hand-offs>
