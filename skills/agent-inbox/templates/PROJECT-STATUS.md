# Project Hub — Cross-Repo Board

Updated: <YYYY-MM-DD> — <one sentence on the latest cross-repo change>.

The single source of truth for work that **spans repositories**. Repo-local work stays in
each repo's own `.agent-inbox/STATUS.md`; this board tracks epics, cross-repo dependencies,
shared contracts, and messages between agents in different repos. See `AGENTS.md` for who
owns what.

## Consolidated — cross-repo state

**Critical path:** <the cross-repo chain that unblocks everything>.
**In flight:** <epic — which repos — owner>.
**Blocked:** <epic/task — waiting on what, in which repo>.

---

## >>> For <Agent> (<date>, from <Agent>) — <SUBJECT>
<Cross-repo message: what changed (and in which repo), why it matters to them, exact action
or "no action needed". Delete once consumed.>

---

## Epics (span 2+ repos)

| Epic    | Title              | Repos touched        | Children (per-repo tasks)        | Status      | Owner |
|---------|--------------------|----------------------|----------------------------------|-------------|-------|
| EPIC-01 | <title>            | repo-core, repo-web  | SRV-012, UI-034                  | in-progress | coord |

## Cross-repo dependencies

| Task    | Repo       | Depends on        | In repo     | Note                          |
|---------|------------|-------------------|-------------|-------------------------------|
| UI-034  | repo-web   | SRV-012           | repo-core   | needs the new API shape first |

## Shared contracts (seams between repos)

| Contract         | Owner (producing side) | Version | Consumers        | File                         |
|------------------|------------------------|---------|------------------|------------------------------|
| public API v1    | agent-a (repo-core)    | 1.3.0   | repo-web, repo-cli | contracts/api-v1.md         |

Change a contract only via a note + a version bump — never a silent edit in two repos.

## Notes

- <date> — <cross-repo decision worth remembering>.
