# Project records

Docsmith records live in the target repository under `.docsmith/`. They make decisions and traceability durable without placing product knowledge in the reusable skill.

Run `python3 <skill-dir>/scripts/docsmith.py init <project-root>` to create the project profile and benchmark, audit, evidence, plan, visual, assessment, review, and gap directories. Initialization refuses to overwrite an existing profile.

For a project created by Docsmith v0.1, read [migrating-v0.1.md](migrating-v0.1.md) before validating with v0.2.

## Project profile

Path: `.docsmith/project.json`

Required shape:

```json
{
  "schema_version": 1,
  "product": {
    "name": "Example Product",
    "repository_root": "."
  },
  "documentation": {
    "source_roots": [],
    "output_root": "docs",
    "audiences": [],
    "terminology_file": null,
    "reference_materials": []
  },
  "evidence": {
    "source_roots": [],
    "api_specs": [],
    "test_roots": []
  },
  "browser": {
    "base_url": null,
    "roles": [],
    "workflow_roots": []
  },
  "publishing": {
    "formats": ["markdown"],
    "commands": []
  },
  "verification": {
    "commands": []
  }
}
```

Reference materials use:

```json
{
  "location": "path-or-url",
  "artifact_class": "administrator-manual",
  "informs": ["information-architecture", "visual-direction"],
  "notes": "Why this is exemplary"
}
```

Allowed `informs` values are project-defined; useful values include `technical-depth`, `task-sequencing`, `reference-design`, `troubleshooting`, `voice`, `visual-direction`, and `whitepaper-argument`.

Do not store credentials in the profile. A profile may name an environment variable or ignored credential-provider path.

## Benchmark record

Path: `.docsmith/benchmark/<benchmark-id>.json`

Use `assets/benchmark.example.json`. A benchmark record contains:

- its purpose and target artifact classes;
- inventoried references with stable IDs, owner, title, revision, class, audience, intended influence, and sampling method;
- citations with stable IDs, reference IDs, page/section or web locators, and observed patterns;
- adopted patterns linked to citations, reader benefits, adaptation rules, and acceptance checks; and
- rejected patterns with reasons.

Validate it with `docsmith.py benchmark <record.json>`. Local reference paths are checked when the record is inside a project workspace.

## Audit record

Path: `.docsmith/audit/<audit-id>.json`

Use `assets/audit.example.json`. The record contains scope, sampled artifacts, reader jobs, findings, evidence, severity, disposition, material worth preserving, and linked gap IDs. Supported dispositions are `preserve`, `revise`, `split`, `retire`, `create`, and `product-gap`.

Validate it with `docsmith.py audit <record.json>`. Narrative Markdown may accompany a validated JSON record; it is not a substitute for one.

## Evidence pack

Path: `.docsmith/evidence/<feature-id>.json`

```json
{
  "schema_version": 1,
  "feature_id": "example-feature",
  "captured_at": "2030-01-02T03:04:05Z",
  "product_version": "1.2.3",
  "sources": [
    {
      "id": "src-ui-1",
      "kind": "observed-ui",
      "location": "docs/evidence/example.png",
      "locator": "settings panel",
      "observed": "The save action reports an applied state."
    }
  ],
  "claims": [
    {
      "id": "claim-1",
      "text": "An authorized operator can save the setting.",
      "status": "verified",
      "source_ids": ["src-ui-1"]
    }
  ],
  "workflows": [
    {
      "id": "workflow-1",
      "role": "operator",
      "preconditions": ["A supported test environment exists."],
      "steps": ["Open the settings panel.", "Save the setting."],
      "positive_check": "The applied state is visible.",
      "negative_check": "An unauthorized identity is denied.",
      "rollback": "Restore the previous reviewed value.",
      "verification": {
        "status": "live-verified",
        "source_ids": ["src-ui-1"],
        "boundary": "Verified in the declared supported environment for version 1.2.3."
      }
    }
  ],
  "gaps": []
}
```

Source `kind` is descriptive rather than a closed taxonomy. Prefer `observed-ui`, `test`, `api-schema`, `source`, `configuration`, `contract`, `existing-doc`, or `primary-external-source` where applicable. Source IDs are unique across the project workspace because gap records may reference them across evidence packs.

Claim states are `verified`, `bounded`, `planned`, and `inferred`. Every claim needs at least one valid source ID. Planned and inferred claims are excluded from operational instructions.

Workflow verification states are `live-verified`, `test-verified`, `implementation-derived`, `document-derived`, `partially-verified`, `blocked`, and `unverified`. Every workflow maps its status to source IDs and states the boundary. A free-form status string is not sufficient.

## Artifact plan

Path: `.docsmith/plans/<artifact-id>.json`

```json
{
  "schema_version": 1,
  "artifact_id": "example-guide",
  "artifact_class": "cookbook",
  "primary_audience": "operator",
  "reader_job": "Complete one bounded configuration outcome.",
  "prerequisite_knowledge": ["Basic account administration"],
  "scope": ["Create and verify one configuration"],
  "out_of_scope": ["Production migration"],
  "evidence_packs": ["example-feature"],
  "required_claim_ids": ["claim-1"],
  "benchmark_pattern_ids": ["pattern-preflight"],
  "reference_materials": [],
  "visuals": [],
  "verification": {
    "mode": "procedure",
    "clean_environment": true,
    "positive_check": "The intended operation succeeds.",
    "negative_check": "An unauthorized operation is denied.",
    "controlled_failure": "Use an invalid prerequisite and follow recovery."
  }
}
```

Verification modes are artifact-specific:

- `procedure` uses `positive_check`, `negative_check`, and `controlled_failure`;
- `decision` uses `decision_check`, `counter_case`, and `evidence_check`; and
- `validation` uses `reproduction_check`, `negative_check`, and `limitation_check`.

Tutorials, cookbooks, manuals, reference, and troubleshooting use `procedure`. Executive and technical whitepapers, reference architectures, and solution briefs use `decision`. Validated designs use `validation`.

Administrator manuals, whitepapers, architectures, validated designs, and solution briefs require a `contract` object so a generic plan cannot pass under a broader or more authoritative label:

- `administrator-manual`: `operating_model`, `navigation_model`, `maintenance_owner`, and nonempty `lifecycle_coverage`, `reference_surfaces`, and `revalidation_triggers`;
- `executive-whitepaper`: `thesis`, `decision_maker`, `evidence_method`, nonempty `alternatives`, and nonempty `limitations`;
- `technical-whitepaper` and `reference-architecture`: the executive fields plus `threat_failure_model` and nonempty `architecture_flows`;
- `validated-design`: `evidence_method`, `topology`, `workload`, `result_evidence`, and nonempty `alternatives`, `limitations`, `test_goals`, `test_non_goals`, and `tested_versions`; and
- `solution-brief`: `position`, `fit`, `next_action`, `evidence_method`, and nonempty `exclusions` and `limitations`.

These fields establish a minimum contract. The artifact-specific reference still governs the full design.

`benchmark_pattern_ids` links the plan to adopted patterns in validated benchmark records. Project validation resolves every ID and requires at least one when a benchmark targets the plan's artifact class. `reference_materials` may still list human-readable paths or URLs; it does not replace the checkable pattern link.

Supported classes are:

- `tutorial`
- `cookbook`
- `procedure`
- `administrator-manual`
- `reference`
- `troubleshooting`
- `executive-whitepaper`
- `technical-whitepaper`
- `reference-architecture`
- `validated-design`
- `solution-brief`

## Quality review

Path: `.docsmith/reviews/<artifact-id>.json`

```json
{
  "schema_version": 1,
  "artifact_id": "example-guide",
  "reviewed_artifact": "docs/example-guide.md",
  "review_mode": "procedure",
  "reviewers": ["technical-reviewer", "reader-reviewer"],
  "scores": {
    "technical_accuracy": 95,
    "reader_success": 95,
    "procedural_completeness": 92,
    "information_architecture": 90,
    "audience_fit": 92,
    "troubleshooting": 90,
    "visual_instruction": 90,
    "editorial_accessibility": 92
  },
  "hard_failures": [],
  "reader_test": {
    "completed": true,
    "elapsed_minutes": 18,
    "unexplained_terms": [],
    "missing_inputs": [],
    "backtracks": [],
    "ui_mismatches": [],
    "screenshot_findings": [],
    "controlled_failure_recovered": true,
    "positive_check_passed": true,
    "negative_check_passed": true
  },
  "notes": []
}
```

The `reader_test` checks depend on `review_mode`:

- `procedure`: `completed`, `controlled_failure_recovered`, `positive_check_passed`, and `negative_check_passed`;
- `decision`: `completed`, `decision_supported`, `alternatives_identified`, `limitations_identified`, and `evidence_chain_understood`; and
- `validation`: `completed`, `results_reproducible`, `non_goals_understood`, `limitations_identified`, and `evidence_chain_understood`.

All scores are integers from 0 through 100. Validation computes the weighted score from [quality-standard.md](quality-standard.md). No score can override a hard failure or failed reader test.

## Visual storyboard

Path: `.docsmith/visuals/<visual-id>.json`

Use the neutral example in `assets/visual.example.json`. A storyboard records one or more target `artifact_ids`, section, reader question, workflow state, focal content, planned capture conditions, caption and alt-text intent, sensitivity risks, revalidation triggers, original source, derivatives, and status.

Statuses are `planned`, `captured`, and `verified`. `captured` and `verified` require `source_path`; project-wide validation also requires a verified source to exist. Project validation checks both directions: every plan visual ID must exist and every visual must explicitly name each plan that uses it. Validate one record with:

```bash
python3 <skill-dir>/scripts/docsmith.py visual <record.json>
```

## Phase assessment

Path: `.docsmith/assessments/<assessment-id>.json`

Use `assets/assessment.example.json` for a benchmark, audit, discovery, design, or capture checkpoint. It records scope, reviewers, findings, blockers, and the next boundary without pretending the artifact is ready to publish. Validate it with `docsmith.py assessment <record.json>`.

Publication reviews under `.docsmith/reviews/` remain strict and cannot carry known hard failures as a passing intermediate state.

## Product-gap finding

Path: `.docsmith/gaps/<gap-id>.json`, optionally accompanied by `.docsmith/gaps/<gap-id>.md`

Use `assets/gap.example.json`. Record:

- affected reader and task;
- exact stopping point;
- missing product or evidence capability;
- supported workaround, if any;
- risk of documenting an internal workaround;
- recommended product, packaging, observability, or evidence change; and
- what can be published honestly meanwhile.

The JSON record also carries status, evidence source IDs, an optional owner, and resolution evidence. A resolved gap requires resolution evidence. Project validation resolves its source IDs to evidence packs. A Markdown narrative without a same-stem JSON record fails validation.
