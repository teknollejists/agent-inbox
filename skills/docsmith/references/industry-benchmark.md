# Industry documentation benchmark

This vendor-neutral baseline was derived from current first-party enterprise documentation sampled on 2026-10-14. Use it to fill gaps in user-supplied references, not to copy vendor wording, visual identity, product terminology, screenshots, diagrams, configuration, or claims.

## The four promises

An excellent documentation system makes four promises visible:

1. **Fit:** the reader can determine whether the scenario, version, platform, role, and topology apply.
2. **Action:** the reader can complete a bounded task without guessing hidden prerequisites.
3. **Proof:** the reader can distinguish the intended outcome from a merely completed configuration.
4. **Recovery:** the reader can diagnose failure, return to a known-good state, and collect useful escalation evidence.

## System-level patterns

- Begin with an artifact contract: class, reader, outcome, scope, non-scope, applicability, evidence, risk, owner, and revalidation trigger.
- Build linked artifacts for distinct reader jobs instead of compiling every topic into one manual.
- Explain concepts and selection criteria before deployment; connect deployment to reference, operation, troubleshooting, and lifecycle material.
- Maintain version-to-platform-to-document compatibility and visible revision history.
- Test consequential procedures with an independent reader from the declared starting state.
- Retire or label stale and unsupported content rather than leaving it indistinguishable from current guidance.

## Artifact overlays

### Manuals and reference

Declare versions, editions, platforms, roles, licensing, deployment modes, and interface differences. Explain component relationships, trust boundaries, ownership, state transitions, and evaluation order. For every field or parameter, document purpose, type, accepted values, default, requiredness, validation, dependencies, side effects, security and audit implications, and version lifecycle. A gap is preferable to an invented default or constraint.

### Tutorials, cookbooks, and deployment guides

State the outcome, selection boundary, start and completion states, topology, ownership, prerequisites, fictional example values, rationale, expected intermediate states, positive and negative verification, failure recovery, cleanup, rollback boundaries, and next operational task. Distinguish a learning path, a reproducible scenario, and a supported deployment.

### Validated designs

Reserve “validated,” “tested,” “proven,” and quantitative capacity language for evidence-backed artifacts. Record alternatives, selection conditions, logical and physical flows, exact versions, dependencies, goals, non-goals, topology, workload, tools, duration, scale, fault injection, test cases, expected and actual results, anomalies, measurements, interpretation, limitations, and revalidation status. Without those records, use “reference architecture” or “design proposal.”

### Troubleshooting

Begin with an exact symptom, affected scope, onset, frequency, and impact. Establish applicability, permissions, safety, data sensitivity, baseline behavior, and recent changes. Order checks from least to most invasive. Explain each diagnostic’s purpose, healthy result, meaningful unhealthy result, and inference. Include corrective action, blast radius, rollback, post-fix verification, recurrence monitoring, escalation boundary, and a redacted evidence bundle.

### Release, upgrade, and lifecycle

Publish build and support status, platforms, changes to capabilities/interfaces/defaults/limits/dependencies/licensing, removals and migrations, known issues, tested upgrade paths, compatibility, preflight, backup, integrity verification, maintenance impact, order constraints, post-checks, downgrade limits, rollback, documentation changes, and end-of-support/archive status.

### Technical whitepapers

Require a declared audience and decision, problem evidence, thesis, alternatives, original architecture and sequence figures, operating model, claim classes, security and failure analysis, limitations, bounded conclusions, and direct references. A benefits narrative plus an architecture picture is a solution brief, not a technical whitepaper.

## Industry-derived hard gates

Publication requires:

- explicit and consistent artifact class, reader, outcome, scope, and non-scope;
- version-matched traceability for material product, security, compatibility, scale, and behavior claims;
- labeled unknown, bounded, planned, and inferred behavior;
- relevant applicability boundaries;
- independent execution of consequential procedures;
- observable success criteria;
- warnings before risk and rollback for reversible consequential change;
- privacy and secret review of prose, output, images, examples, metadata, and support bundles;
- working links, anchors, downloads, and version handoffs; and
- honest use of labels such as “validated,” “whitepaper,” “reference,” and “quickstart.”

## Primary source set

These sources support the abstract benchmark. Recheck their current versions before using them as evidence in a project-specific benchmark.

### Cisco

- [Unified Branch deployment guide](https://www.cisco.com/c/en/us/td/docs/solutions/CVD/Campus/cisco-unified-branch-large-branch-deployment-guide.html)
- [Technical architecture whitepaper](https://www.cisco.com/c/en/us/products/collateral/security/secure-workload/sec-workload-firewall-wp.html)
- [Symptom-led troubleshooting article](https://www.cisco.com/c/en/us/support/docs/security/secure-access/221176-troubleshoot-secure-access-error-login.html)
- [Release notes](https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst9600/software/release/17-15/release_notes/ol-17-15-9600.html)
- [Documentation change history](https://www.cisco.com/c/en/us/td/docs/security/secure-access/changelog/cisco-secure-access-documentation-changes/g_september-2026/securitydocs-changes-2026-09-28.html)
- [Onboarding workflow](https://www.cisco.com/c/en/us/td/docs/security/secure-access/secure-access-help/CiscoSecureAccessHelp/get-started-secure-access-intro/begin-get-started-with-secure-access-workflow.html)

### Fortinet

- [Getting started](https://docs.fortinet.com/document/fortigate/7.2.7/administration-guide/954635/getting-started)
- [Two-site deployment example](https://docs.fortinet.com/document/fortigate/7.0.0/administration-guide/913287)
- [Troubleshooting methodology](https://docs.fortinet.com/document/fortigate/latest/administration-guide/321075/troubleshooting-methodologies)
- [Debug-flow task](https://docs.fortinet.com/document/fortigate/7.4.7/administration-guide/38044)
- [Release notes and known issues](https://docs.fortinet.com/document/fortigate/latest/fortios-release-notes/236526/known-issues)
- [Upgrade-path tool](https://docs.fortinet.com/upgrade-tool) and [upgrade guide](https://docs.fortinet.com/document/fortigate/7.0.0/firmware-upgrade-guide/679832/how-to-upgrade)

### Juniper

- [Day One books](https://www.juniper.net/documentation/jnbooks/us/en/day-one-books)
- [Configuration example](https://www.juniper.net/documentation/us/en/software/junos/routing-policy/topics/example/policy-testing.html)
- [Systematic troubleshooting](https://www.juniper.net/documentation/us/en/software/junos/rip/bgp/topics/topic-map/troubleshooting-network-issues.html)
- [Validated-design reference architecture](https://www.juniper.net/documentation/us/en/software/jvd/jvd-collapsed-dc-fabric-juniper-apstra-access-switches/use_case_and_reference_architecture.html)
- [Validation framework](https://www.juniper.net/documentation/us/en/software/jvd/jvd-dcfabric-5-stage/validation_framework.html)
- [Known limitations](https://www.juniper.net/documentation/us/en/software/junos/release-notes/25.2/junos-release-notes-25.2r1/topics/known-limitations/mx-known-limitations-25.2R1.html) and [archive policy](https://www.juniper.net/documentation/us/en/internal/archives/archives.pdf)
