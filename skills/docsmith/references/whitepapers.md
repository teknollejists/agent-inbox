# Whitepaper engineering

A whitepaper is a defensible argument for a declared reader. It is not a long brochure, a reformatted manual, or a product overview with footnotes.

## Select the contract

Choose exactly one primary contract:

| Class | Reader job | Required evidence |
| --- | --- | --- |
| `executive-whitepaper` | Understand a consequential problem and make a direction or investment decision | Credible external problem evidence, explicit assumptions, alternatives, business and operating implications, limitations |
| `technical-whitepaper` | Evaluate how an architecture or technical approach works and where it applies | Original architecture and sequence figures, versioned product evidence, alternatives, threat/failure model, operating model, limitations |
| `validated-design` | Reproduce and evaluate tested behavior under declared conditions | Test bed, versions, workload, goals, non-goals, cases, expected and actual results, anomalies, evidence, bounded conclusions |
| `solution-brief` | Obtain a concise orientation to a problem and proposed capability | Accurate benefit and capability evidence; no implied validation or exhaustive technical treatment |

If evidence does not meet the selected contract, narrow the claim or change the artifact class. Never preserve a prestigious label by weakening its meaning.

## Reference whitepapers

Ask for representative papers during reference intake. For each paper, identify:

- contract and intended decision-maker;
- thesis and evidence chain;
- source quality and citation style;
- argument structure and pacing;
- use of diagrams, sequences, tables, and callouts;
- treatment of alternatives, risks, and limitations;
- relationship between claims and product evidence; and
- elements to adopt, reject, or adapt.

Reference whitepapers are evidence about editorial and argument design. They are not evidence about the target product. Do not reuse their statistics or conclusions without independently checking and citing the original source.

When positioning against competing architectures or vendor approaches in a technical whitepaper, cite published vendor engineering reports (e.g., Cloudflare, Tailscale, ZeroTier, NetBird, Google BeyondCorp), IETF RFCs, primary kernel/database/tooling source specifications (e.g., Linux kernel files/functions, PostgreSQL concurrency sections, ESnet `iperf3`), and peer-reviewed academic / `arXiv` studies using **Full IEEE Reference Format**:
- Use clean bracketed numbers (`[1]`, `[14]`) in-text so parenthetical author names do not clutter technical metrics.
- Give complete, unabbreviated bibliographic entries with hanging `[N]` labels, full authors, exact article/specification titles, venue/RFC/arXiv identifiers, exact section or source-file pointers (`sec. IV`, `drivers/net/tun.c`), publication dates, and live-verified (`HTTP 200`) clickable canonical URLs or DOIs.

## Minimum technical structure

1. Title, document class, owner, publication date, revision, and claim-status legend.
2. Abstract or executive decision in plain language.
3. Audience, assumed knowledge, scope, non-scope, and role-based reading map when useful.
4. Problem model supported by primary citations.
5. Thesis and design principles.
6. Alternatives and decision criteria, including when not to choose the proposed approach.
7. Reference architecture with component ownership and relevant data, control, identity, management, trust, enforcement, logging, encryption, and failure boundaries.
8. Important flows as numbered sequences.
9. Deployment and operating model, staged adoption, verification, and rollback.
10. Evidence section labeling assertions as observed, measured, derived, externally sourced, designed, planned, bounded, or inferred.
11. Security analysis, failure behavior, residual risk, unsupported combinations, and limits.
12. Conclusions no broader than the evidence.
13. References with source owner, title, revision/date, and direct location.
14. Handoffs to implementation, reference, release, and troubleshooting artifacts.

An executive paper may compress technical implementation, but it must retain alternatives, assumptions, limitations, source quality, and the operational consequences of the decision.

## Claim ledger

Maintain a project-owned ledger for material assertions:

| Claim | Class | Evidence | Applicability | Limitation | Status |
| --- | --- | --- | --- | --- | --- |

Treat market size, breach cost, adoption rates, performance, scale, security effectiveness, compatibility, automation, and validation language as high-risk claims. Prefer primary sources, explain study boundaries, and distinguish measured results from interpretation.

## Figures

Every figure must advance the argument. Use original diagrams with:

- a stated reader question;
- a legend and consistent visual grammar;
- labeled boundaries, roles, and direction;
- a caption stating the conclusion rather than restating the title;
- meaningful alt text and a text equivalent; and
- version and evidence provenance where the figure represents implemented behavior.

Decorative architecture boxes do not substitute for flows, failure behavior, or ownership.

## Whitepaper hard failures

Block publication for:

- an unsupported thesis or material claim;
- a fictional incident presented as fact;
- uncited external statistics;
- a product benefit substituted for a mechanism or evidence chain;
- no meaningful alternative or selection boundary;
- conclusions broader than the evidence;
- reference material copied or visually imitated;
- architecture without relevant flows or failure boundaries; or
- “validated,” “tested,” or quantitative language without reproducible records.

## Review

Use both a technical reviewer and a decision-reader reviewer. The technical reviewer checks mechanisms, applicability, evidence, and limitations. The decision reader states the decision the paper supports, the alternatives, the principal risks, and the evidence they found persuasive. A paper fails if either reader must infer the thesis, scope, or material caveats.
