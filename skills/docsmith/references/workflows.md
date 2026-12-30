# Workflows

Load the section matching the current request. Each workflow ends when its named evidence exists, not when a plausible draft exists.

## Benchmark

Use when reference publications or an industry quality target should shape the work.

1. Complete reference intake from [benchmarking.md](benchmarking.md).
2. Separate product-fact sources from quality/style exemplars.
3. Compare artifact classes with like artifacts.
4. Record local PDF or site citations with a stable reference ID, page/section locator, sampling method, and observed pattern.
5. Produce and validate a benchmark record with an artifact-specific acceptance rubric.

Complete when every adopted pattern has a cited exemplar, a reason it fits the target reader, and a checkable acceptance criterion.

## Audit

Use to assess existing documentation without rewriting it.

1. Inventory artifacts, audiences, versions, publication surfaces, source ownership, and known validation state.
2. Build a reader-job map: learn, decide, plan, deploy, configure, reference, operate, troubleshoot, recover.
3. Sample claims against product evidence and procedures against the running product when available.
4. Inspect rendered output where visual design matters.
5. Preserve strong material; identify inaccuracies, gaps, duplication, weak teaching, broken reader paths, and product blockers.
6. Produce and validate an audit record with a prioritized backlog, evidence, impact, disposition, and recommended artifact class.

Complete when each finding identifies an affected reader and artifact, supporting evidence, severity, and a concrete disposition: preserve, revise, split, retire, create, or product gap.

## Discover

Use before substantial new documentation or when evidence is stale.

1. Read the project profile and terminology source.
2. Inspect relevant UI routes/components, handlers, schemas, permissions, tests, configuration, and deployment assets.
3. Operate the controlled product path when available; distinguish observation from implementation inference.
4. Record sources, claims, workflows, conflicts, and gaps in an evidence pack. Every workflow needs a verification status, supporting source IDs, and an explicit boundary.
5. Validate the pack with `docsmith.py evidence` or the project-wide `validate` command.

Complete when every planned factual claim and procedure step has evidence or is explicitly blocked.

## Design

Use after discovery and before drafting.

1. Select one primary artifact class from [artifact-contracts.md](artifact-contracts.md).
2. Lock the primary audience, reader job or decision, prerequisite knowledge, scope, exclusions, and version boundary.
3. Choose evidence packs and required claims.
4. Design the reader journey, persistent scenario, visual plan, navigation, and verification method.
5. Record the result as an artifact plan and validate it.

Use `procedure` for one bounded governed change. Reserve `administrator-manual` for a designed book or substantial manual section with lifecycle coverage.

Complete when another writer could draft without guessing the audience, genre, evidence, or verification target.

## Capture

Use when product screens or observed behavior materially help the reader.

1. Read [screenshots.md](screenshots.md).
2. Create the storyboard before opening the browser.
3. Use an intentionally safe documentation environment when possible.
4. Perform the real task and capture meaningful intermediate and final states.
5. Store original captures, provenance, and annotated derivatives separately.
6. Review actual pixels for privacy, legibility, and instructional value.

Complete when every retained image teaches a named action or state, remains legible at publication size, has text-equivalent instruction, and has verified provenance.

## Write

Use after the artifact plan and evidence pack validate.

1. Load only the chosen contract from [artifact-contracts.md](artifact-contracts.md).
2. For whitepapers or validated designs, also load [whitepapers.md](whitepapers.md).
3. Outline around the reader journey or decision, not the repository structure.
4. Draft with claim IDs available during review; remove internal IDs from reader prose when the publication system uses a sidecar claim ledger.
5. Explain concepts at the point of need. Keep reference exhaustive and procedures executable.
6. Add figures only when they carry reasoning or reduce reader effort.
7. Record product gaps instead of inventing transitions.

Complete when the draft satisfies its artifact contract and every factual claim is traceable.

## Verify

Use before any customer-ready or publication-ready claim.

1. Read [quality-standard.md](quality-standard.md).
2. Validate project records.
3. Review every claim against its evidence and version boundary.
4. Execute consequential procedures from a clean supported environment using only the document and declared prerequisites.
5. Test a controlled failure and the documented recovery.
6. Review information architecture, accessibility, links, figures, screenshots, and rendered output.
7. Record scores, reader-test observations, and hard failures in a review record.
8. Revise until no hard failure remains and the weighted score reaches the threshold.

Complete only when the review record passes validation and its underlying observations are real.

Publication reviews always enforce the release gate. For an earlier benchmark, audit, discovery, design, or capture checkpoint with known findings, create an assessment record instead of weakening a review record.

## Publish

Use after verification.

1. Confirm the requested publication action and destination are authorized.
2. Run only the project-owned publication commands from the profile.
3. Preserve one governed editorial source.
4. Check links, anchors, assets, accessibility, page flow, clipping, and distribution-relative references.
5. Record output versions and the evidence/review used for release.

Complete when the intended formats render correctly, the review remains applicable to their exact content, and no alternate editable source was introduced.

## Impact

Use after product, schema, route, terminology, or workflow changes.

1. Resolve changed paths or contracts to evidence source IDs.
2. Resolve those sources to claims and artifact plans.
3. Classify impact: no reader effect, editorial review, procedure rerun, screenshot recapture, compatibility update, or full artifact redesign.
4. Reverify only the affected scope plus shared contracts.

Complete when every changed source has a documented impact disposition and affected artifacts are queued for the correct verification depth.

## Gap

Use when documentation cannot truthfully deliver the reader outcome.

1. Record the reader, task, exact stopping point, and missing product/evidence capability in a gap JSON record. A same-stem Markdown file may carry the narrative.
2. State the safe supported workaround, if one exists.
3. Explain the risk of documenting an internal or unsupported workaround.
4. Recommend the smallest product, packaging, observability, or evidence change that enables honest documentation.
5. Define what can be published meanwhile.

Complete when the gap has an owner-facing decision and the affected document no longer implies unsupported success.
