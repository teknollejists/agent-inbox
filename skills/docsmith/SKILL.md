---
name: docsmith
description: Engineer evidence-backed software documentation systems, including documentation audits, tutorials, administrator manuals, cookbooks, reference pages, troubleshooting runbooks, validated designs, and executive or technical whitepapers. Use for substantial product documentation that must be derived from code, APIs, tests, a running UI, or reference publications and verified for reader success. Do not use for casual copyediting or a small README update.
metadata:
  version: "0.2.0"
---

# Docsmith

Produce documentation that a declared reader can trust and successfully use. Treat product evidence, reader outcomes, and editorial design as separate workstreams that converge in the final artifact.

## Start

1. Read `.docsmith/project.json` when it exists. Otherwise inspect the repository and run `python3 <skill-dir>/scripts/docsmith.py init <project-root>` when the user wants a reusable project setup.
2. Identify the requested workflow: **benchmark**, **audit**, **discover**, **design**, **capture**, **write**, **verify**, **publish**, **impact**, or **gap**.
3. Identify the primary artifact class and reader. If either is ambiguous and would materially change the result, resolve it before substantial writing.
4. Inspect the project profile and conversation for user-supplied reference material. When none is present, ask once whether the user has representative manuals, guides, whitepapers, screenshots, documentation sites, or brand material to emulate. Continue without them if the user declines and emulation was not an explicit requirement.

Read [references/workflows.md](references/workflows.md) for the selected workflow. Read only the artifact-specific section in [references/artifact-contracts.md](references/artifact-contracts.md). For substantial work, also read the evidence and quality references named by that workflow.

## Invariants

- **Evidence:** Build or update an evidence pack before asserting product facts. Use observed behavior, accepted tests and schemas, implementation, contracts, and existing docs in that order. Write confident, authoritative customer-facing prose for implemented capabilities; never leak internal audit caveats, test-harness boundaries, fake command placeholders, or browser DevTools workarounds into customer documentation.
- **Classification:** Give every artifact one primary class and one primary reader job. A solution brief is not a technical whitepaper; reference is not a tutorial; a bite-sized SMB cookbook (`cookbook`) is not a heavy governance change-control procedure (`procedure`).
- **Reader:** Verify consequential procedures from a clean environment using only the document and declared prerequisites. Rendering success is not reader success.
- **Gaps:** Record missing onboarding, packaging, observability, recovery, or product behavior as a product gap in `.docsmith/gaps/`. Never work around a missing UI control by instructing the reader to open browser DevTools, paste raw `fetch()` scripts, or substitute fake placeholder binary names.
- **References:** Learn transferable patterns from exemplars. Do not copy their prose, artwork, layouts, customer facts, statistics, product terminology, or trade dress. Reference publications are style and quality evidence, not product-fact evidence.
- **Portability:** Keep product configuration, names, commands, routes, screenshots, and adapters in the target project. The Docsmith package is project-neutral.
- **Authorization:** Repository access does not authorize live deployment, publication, credential use, account changes, or production mutations. Obtain any required approval at the action boundary.

## Records

Use these project-owned records for repeatable work:

- `.docsmith/project.json` — project paths, audiences, reference materials, and project-owned commands;
- `.docsmith/benchmark/*.json` — sampled references, page/section citations, adopted patterns, and acceptance checks;
- `.docsmith/audit/*.json` — reader jobs, sampled artifacts, findings, evidence, and dispositions;
- `.docsmith/evidence/*.json` — source records, claims, workflows, and gaps;
- `.docsmith/plans/*.json` — artifact class, audience, reader job, scope, evidence, and verification design;
- `.docsmith/visuals/*.json` — screenshot or figure storyboards, capture provenance, and revalidation triggers;
- `.docsmith/assessments/*.json` — non-publication reviews of benchmark, audit, discovery, design, or capture phases;
- `.docsmith/reviews/*.json` — publication-gated quality reviews, hard failures, and reader-test observations; and
- `.docsmith/gaps/*.json` — product or evidence blockers documentation cannot solve, with optional same-stem Markdown narratives.

Read [references/project-records.md](references/project-records.md) before creating or changing these records. Validate them with:

```bash
python3 <skill-dir>/scripts/docsmith.py validate <project-root>
python3 <skill-dir>/scripts/prose_audit.py <published-html-or-md> [--allow-proof]
```

`docsmith.py validate` proves record structure and traceability; `prose_audit.py` enforces human prose cadence (`5/5` SlopMonster de-slop gate) and the strict **zero-em-dash** rule (`—` / `&mdash;` forbidden).

## Reference intake

When references are supplied:

1. inventory each item with its owner/source, date or version, artifact class, intended audience, and the quality it should inform;
2. inspect the actual artifact, including rendered pages when layout matters;
3. extract patterns for structure, navigation, pacing, evidence, visuals, troubleshooting, and voice;
4. record patterns in a project-specific benchmark with direct citations; and
5. turn the patterns into acceptance criteria for the planned artifact.

Read [references/benchmarking.md](references/benchmarking.md) for the comparison method. When building whitepapers, also read [references/whitepapers.md](references/whitepapers.md).

## Evidence boundary

Every publishable claim and verified workflow must map to one or more evidence source IDs. Give each workflow an explicit verification status and boundary. Resolve conflicting sources before writing the affected claim. Keep secrets and customer data outside publishable records.

For UI documentation, operate a controlled environment when available. Create a screenshot storyboard before capture and retain original captures separately from annotated teaching derivatives. Read [references/screenshots.md](references/screenshots.md).

## Quality gate

Read [references/quality-standard.md](references/quality-standard.md) before verification. Publication requires:

- no hard failure (including zero em-dashes `—` / `&mdash;` anywhere in prose, headings, or tables, and `5/5 CLEAN` on `scripts/prose_audit.py`);
- a weighted quality score of at least 90;
- successful clean-room execution for every consequential procedure;
- claim-to-evidence traceability;
- safe and instructional visuals;
- resolved or explicitly deferred product gaps; and
- correct artifact classification.

If evidence or reader testing contradicts the draft, revise the artifact or narrow its claim. Never lower the gate to preserve completed-looking output.

## Finish

Report:

- artifacts created or changed;
- artifact class and primary reader;
- evidence and reference materials used;
- verification performed and its result;
- unresolved product or evidence gaps; and
- the exact next review or publication boundary.

Do not claim the documentation is verified when only structural checks passed.
