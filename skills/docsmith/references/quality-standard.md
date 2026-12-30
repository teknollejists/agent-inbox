# Quality standard

Quality means the declared reader can make the intended decision or complete the intended task using accurate, maintainable, accessible documentation.

## Weighted review

Score each dimension from 0 through 100:

| Key | Dimension | Weight |
| --- | --- | ---: |
| `technical_accuracy` | Technical accuracy and evidence | 20% |
| `reader_success` | Reader task success | 20% |
| `procedural_completeness` | Procedural completeness and recovery | 15% |
| `information_architecture` | Information architecture and findability | 10% |
| `audience_fit` | Audience fit and concept teaching | 10% |
| `troubleshooting` | Troubleshooting usefulness | 10% |
| `visual_instruction` | Visual and screenshot instruction | 10% |
| `editorial_accessibility` | Editorial consistency and accessibility | 5% |

The publication threshold is 90/100.
Every dimension must also score at least 70. A high total cannot conceal a critical weak area.

Score from observed evidence, not impressions alone. A dimension score should name strengths, defects, and the pages or workflows sampled in review notes.

## Hard failures

Any hard failure blocks publication:

- invented control, command, API, state, or capability;
- factual or security-critical error;
- failed clean-room procedure;
- unstated privilege transition;
- missing rollback for a consequential change;
- no safe recovery for a documented common failure;
- actual secrets, private keys, or live customer PII in a publication asset (note: RFC 1918 / RFC 5737 / lab names and addresses are teaching aids, NOT sensitive data—never mask or redact form inputs, lab IPs, or friendly resource names into `[omitted]` or gray bars);
- screenshot used as the sole instruction, or a primary teaching screenshot that clips a topology canvas, misses the active dialog/control being explained, duplicates another figure's image bytes, or displays disabled/unhealthy/error states in place of a working example;
- defensive audit-speak, test-harness caveats, "claim status: implemented with bounded evidence" banners, or meta-commentary about what a screenshot "does not establish" leaked into customer-facing prose;
- fake placeholder executable/command names (such as `executable-from-approved-package`) or browser DevTools / raw console `fetch()` workarounds in customer or administrator guides;
- mid-word character-by-character table column wrapping in rendered HTML/PDF output (caused by CSS `overflow-wrap: anywhere` on `td`/`th`);
- any em-dash character (`—`, `&mdash;`, `&#8212;`, `&#x2014;`) anywhere in prose, titles, captions, or table cells (use periods, colons, commas, parentheses, or `n/a` instead);
- failing the human-prose cadence check (`python3 <skill-dir>/scripts/prose_audit.py <artifact> [--allow-proof]` below `5/5`, including AI hype vocabulary like `delve`/`leverage`/`seamless`/`robust`/`unlock`/`cutting-edge`/`intuitive`, canned `"not just X, but Y"` contrasts, or 4+ stacked hyphenated compound modifiers in one sentence; never fake personality with forced fragments, slang, or invented opinions);
- whitepaper thesis unsupported by evidence;
- product gap disguised as a documentation step; or
- incorrect artifact classification.

Record a short concrete description in `hard_failures`; do not use codes that hide the problem.

## Independent reader test

The reviewer must not have authored the artifact. For a procedure, give the reviewer only:

- the candidate artifact;
- declared prerequisites;
- a clean supported environment; and
- the identity/role claimed by the artifact.

Record:

- completion and elapsed time;
- unexplained terms;
- missing inputs and where they were found;
- backtracks;
- mismatched labels, states, commands, or results;
- screenshot usefulness;
- recovery from one controlled failure;
- final positive check; and
- final negative/control check.

A beginner reviewer receives no hidden product architecture. A technical reviewer may have only the prerequisite knowledge stated in the plan.

For a decision artifact, record whether the intended reader can state the supported decision, meaningful alternatives, material limitations, and the evidence chain. For a validation artifact, record whether an independent technical reader can reproduce the declared results and identify non-goals, limitations, and supporting evidence. Do not force procedural rollback language onto a whitepaper.

## Accuracy review

For every consequential claim:

1. resolve the claim ID to its evidence source IDs;
2. confirm the evidence applies to the documented version and scenario;
3. confirm the prose does not broaden the evidence;
4. confirm limitations and failure behavior are visible where the reader decides; and
5. confirm commands, paths, labels, values, and expected states match actual behavior.

Sample-based claim review is insufficient for security, authorization, data-loss, recovery, and destructive procedures.

## Editorial review

Evaluate the artifact as a whole:

- the opening sets the reader's job and scope;
- prerequisites arrive before they block progress;
- concepts appear at the point of need;
- headings expose the reader path;
- examples remain coherent across the artifact;
- warnings are specific and actionable;
- repetition protects safety rather than padding length;
- tables improve lookup rather than compressing prose indiscriminately;
- terminology is consistent and defined;
- citations support the claims beside them; and
- the ending confirms outcome and next action.

Readability metrics are diagnostic only. Do not optimize to a target grade at the cost of precision.

## Visual review

Inspect rendered output at its actual intended size. Confirm:

- typography, spacing, and hierarchy support scanning;
- no clipping, overlap, broken glyphs, or orphaned headings;
- tables and code remain legible;
- figures carry an argument or reduce cognitive load;
- screenshot focal controls are readable;
- captions state the conclusion;
- color is not the only signal;
- alt text is meaningful; and
- page and chapter transitions feel deliberately authored.

Hashes, dimensions, and automated bounds checks support visual review; they do not replace it.

## Publication decision

Use this gate only for an artifact proposed for publication. Earlier benchmark, audit, discovery, design, and capture checkpoints belong in assessment records, where unresolved findings are expected and visible.

Approve only when:

- the calculated score is at least 90;
- every dimension score is at least 70;
- `hard_failures` is empty;
- the applicable procedure, decision, or validation reader test completed and all mode-specific checks passed;
- product and evidence gaps are resolved or the artifact is truthfully narrowed; and
- the rendered artifact still matches the reviewed source.
