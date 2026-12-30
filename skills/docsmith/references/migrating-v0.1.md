# Migrate v0.1 project records to v0.2

Docsmith v0.2 makes pilot records machine-checkable. Preserve the original meaning and evidence; do not manufacture data merely to satisfy validation.

## Benchmark and audit

Keep useful Markdown narratives. Add at least one JSON record under each directory using `assets/benchmark.example.json` and `assets/audit.example.json`.

For benchmark records:

- inventory each reference with a stable ID and sampling method;
- give every page, section, or web observation a citation ID; and
- link each adopted pattern to citation IDs and a checkable acceptance criterion.

Add the applicable adopted pattern IDs to each artifact plan's `benchmark_pattern_ids` list. Project validation resolves the links and requires them when a benchmark targets that artifact class.

For audit records, carry forward reader jobs, sampled artifacts, findings, evidence, severity, disposition, preserved material, and gap IDs.

## Workflow evidence

Replace a free-form `verification_status` string with:

```json
"verification": {
  "status": "test-verified",
  "source_ids": ["src-test-1"],
  "boundary": "Verified in an isolated executable fixture; no deployed browser run was performed."
}
```

Choose the narrowest accurate status: `live-verified`, `test-verified`, `implementation-derived`, `document-derived`, `partially-verified`, `blocked`, or `unverified`.

## Visual relationships

Replace singular `artifact_id` with `artifact_ids`. Include every plan that lists the visual:

```json
"artifact_ids": ["example-tutorial", "example-procedure"]
```

Project validation checks both directions.

## Bounded administrator work

Change `administrator-manual` to `procedure` when the artifact governs one bounded change rather than serving as a book or comprehensive manual section. Preserve `verification.mode` as `procedure`.

## Gaps

Create a JSON record beside each gap narrative using `assets/gap.example.json`. Carry forward the affected readers and tasks, exact stopping point, missing capability, supported workaround or `null`, workaround risk, recommendation, honest publication boundary, evidence source IDs, status, optional owner, and resolution evidence.

## Phase assessments

Use `.docsmith/assessments/*.json` for intermediate benchmark, audit, discovery, design, or capture findings. Do not convert known blockers into a passing publication review.

## Finish

Run:

```bash
python3 <skill-dir>/scripts/docsmith.py validate <project-root>
```

Completion means every reported migration error is resolved through truthful records. Structural success is still not publication approval.
