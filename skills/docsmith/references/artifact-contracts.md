# Artifact contracts

Select one primary contract per artifact. Shared evidence may support companion artifacts, but their prose, sequence, and assumptions must remain audience-specific.

## Tutorial or getting started

**Reader job:** learn by completing one controlled success.

Require:

- one bounded learning objective;
- declared prerequisite knowledge and a safe sample environment;
- a persistent scenario and sample values;
- concepts introduced immediately before use;
- ordered actions with expected intermediate states;
- a successful final state;
- recovery from common mistakes; and
- a next-step bridge to how-to and reference material.

Exclude exhaustive field reference and unrelated deployment variants from the main path.

## How-to or cookbook (Bite-Sized SMB / Fast-Action Recipe)

**Reader job:** accomplish one real-world outcome quickly (typically 1–2 pages, modelled on Fortinet Cookbook recipes) without wading through architecture theory or compliance caveats.

Require:

- action-oriented title stating the exact outcome (e.g., *Allow User X to Reach Web App Y*, *Share a Branch Office Printer*, *Connect Branch-A to HQ*);
- a 1–2 sentence outcome summary plus a compact topology diagram showing the exact sample names and RFC 1918 / lab IPs used in the steps;
- a short **Before you start** checklist (3–4 plain-English bullets);
- 5–8 numbered configuration steps using exact visible UI labels, real command/binary names, and screenshots with visible sample values (and numbered callouts `① ② ③` where order matters);
- a concise **Test that it works** section (what the allowed user sees, and a quick check that unauthorized users are blocked);
- a short **How to undo** step and a compact 3-row **Symptom → Cause → Fix** table.

Never inject defensive test-harness disclaimers, `Claim status:` banners, fake command placeholders, or browser DevTools workarounds into a cookbook. If a feature is not yet implemented in the UI, write the clean target workflow prose and mark the screenshot storyboard `planned` until UI capture is ready.

## Governed procedure

**Reader job:** execute one bounded administrative or operational change under explicit control and evidence requirements.

Require:

- change objective, owner, approver, role separation, and risk class;
- exact applicability, start state, maintenance or disruption boundary, and prerequisites;
- preflight evidence and a recorded last-known-good state;
- ordered actions with decision points, intermediate states, and audit expectations;
- positive and negative verification against the intended outcome;
- rollback trigger, method, limits, and proof of restoration;
- active-session, propagation, dependency, and residual-state treatment;
- evidence bundle and handoff to monitoring or support; and
- change-record fields that can be completed without inventing product behavior.

Use a cookbook for a reusable outcome-oriented recipe. Use a governed procedure when execution control, evidence, and restoration are part of the reader's primary job. Use an administrator manual only for a designed operational system rather than one bounded change.

## Administrator or operator manual

**Reader job:** deploy, configure, operate, recover, and retire the product safely.

Design the book before assembling topics. Require:

- audience and role map;
- product model, terminology, and component responsibilities;
- planning and reference topologies;
- installation, upgrade, migration, backup, recovery, and decommissioning;
- security and trust boundaries;
- configuration and field reference links;
- monitoring, audit, capacity, and lifecycle states;
- task-focused procedures and cookbooks;
- symptom-based diagnostic paths;
- compatibility, defaults, limits, and version scope;
- chapter introductions and transitions;
- glossary, indexes or equivalent findability aids; and
- persistent examples that reduce relearning.

Do not confuse a topic bundle with a designed manual.

The artifact plan must also prove book-level intent through an `administrator-manual` contract covering its operating model, navigation model, maintenance owner, lifecycle coverage, reference surfaces, and revalidation triggers. A bounded change without that contract is a `procedure`.

## Reference page

**Reader job:** answer an exact factual question quickly.

Require as applicable:

- purpose and entry conditions;
- required role and permissions;
- every visible or public field, action, state, error, and validation rule;
- types, defaults, accepted values, normalization, and limits;
- dependencies and side effects;
- security, cost, performance, and outage consequences;
- audit, API, event, and configuration identifiers;
- version and compatibility boundaries; and
- links to tasks and troubleshooting.

Prefer scan-friendly tables and stable anchors. Keep teaching narrative in concept or task artifacts.

## Troubleshooting or recovery runbook

**Reader job:** isolate an observable failure and restore service safely.

Require:

- scope and safety boundary;
- starting symptoms in reader language;
- decision tree or ordered isolation path;
- safe evidence to collect;
- exact inspection locations and commands;
- expected and abnormal results;
- corrective action and rollback;
- verification after recovery;
- escalation boundary and redacted support bundle; and
- explicit warnings against disabling security controls as a routine fix.

## Executive or market whitepaper

**Reader job:** make a strategic, security, or investment decision.

Require:

- named decision-maker and decision;
- differentiated thesis;
- primary-source market, standards, or threat context;
- business and operational stakes without invented ROI;
- alternatives and trade-offs;
- bounded solution position;
- adoption pattern;
- limitations and residual risk;
- meaningful visual argument; and
- a specific next action.

The product is evidence in the argument, not the outline of the paper.

## Technical architecture whitepaper

**Reader job:** evaluate how the system works and whether its properties fit the environment.

Require:

- system scope and non-goals;
- assets, actors, adversaries, trust assumptions, and threat model;
- component responsibilities and trust boundaries;
- identity, control, and data-plane flows;
- relevant cryptographic and authorization boundaries;
- lifecycle or protocol sequence diagrams;
- alternatives considered and rejection criteria;
- failure, replay, recovery, and degraded behavior;
- reference deployment and ownership;
- versioned evidence/test method and results; and
- residual risks and unsupported combinations.

## Reference architecture or validated design

**Reader job:** deploy an exact design for a declared scenario.

Require:

- intended use and design constraints;
- exact tested versions and components;
- topology, scale, workload, and environmental assumptions;
- configuration ownership and prerequisites;
- design decisions and alternatives;
- implementation sequence;
- configuration excerpts with evidence;
- validation plan, observed results, and negative tests;
- operations, capacity, failure, and recovery behavior;
- variation points and unsupported changes; and
- reproducible evidence references.

Use **validated design** only when the stated design was actually executed and verified.

## Solution brief

**Reader job:** understand fit quickly and choose a next conversation or evaluation.

Require:

- concise audience-specific problem;
- high-level solution model;
- one or two figures that explain the differentiator;
- bounded outcomes;
- deployment fit and exclusions;
- proof points that match available evidence; and
- direct next action.

Keep it short. Do not inflate it into a whitepaper through page furniture.
