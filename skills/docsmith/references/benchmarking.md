# Benchmarking reference material

Reference material is optional unless the user explicitly asks to emulate an established documentation standard. It informs quality and design; it never establishes facts about the target product.

## Intake conversation

Before substantial discovery, inspect the conversation and project profile for references. If none exist, ask once:

> Do you have representative manuals, guides, whitepapers, documentation sites, screenshots, or brand material whose quality or style this work should emulate? Paths, URLs, or attached files are all useful. I will extract transferable patterns, not copy their prose or visual identity.

Do not block ordinary documentation work if the user has no references. If emulation is an explicit requirement, wait for the required material or agree on a public benchmark before designing the artifact.

For each supplied item, record:

- location and source owner;
- title, revision/date, and version applicability;
- artifact class and primary reader;
- why the user considers it exemplary;
- the dimensions it should inform; and
- access, licensing, confidentiality, or quotation constraints.

Use a validated `.docsmith/benchmark/*.json` record. Give every reference and citation a stable ID. A local PDF citation records a page and section; a web citation records a direct URL plus heading or stable fragment. Record the sampling method so a cover-page inspection cannot masquerade as an artifact review.

Useful dimensions include technical depth, information architecture, task sequencing, navigation, troubleshooting, evidence design, visual direction, voice, and whitepaper argument.

## Inspect the artifact itself

Do not benchmark from a filename, cover, abstract, or search snippet. Inspect the relevant pages and, when layout matters, the rendered artifact. Sample at minimum:

- opening and reader orientation;
- table of contents and navigation;
- one concept section;
- one consequential procedure;
- one reference or lookup section;
- troubleshooting or limitations;
- visuals, captions, and callouts;
- ending, next actions, references, and revision information.

For a large documentation site, select representative pages by reader job and record the sampling method. For a PDF, inspect both extracted text and rendered pages.

## Pattern extraction

Create a project-owned benchmark record whose adopted patterns contain the equivalent of:

| Pattern | Evidence in reference | Reader benefit | Adaptation rule | Planned acceptance check |
| --- | --- | --- | --- | --- |
| Prerequisites precede action | Page/section citation | Avoids mid-task blocking | Express using target-product evidence | Clean reader starts without hidden inputs |

Extract patterns at four levels:

1. **System:** artifact families, audience routing, versioning, lifecycle, and feedback.
2. **Artifact:** opening contract, section sequence, depth, evidence, and handoffs.
3. **Page:** headings, tables, warnings, examples, captions, and cross-links.
4. **Sentence:** voice, terminology, density, and treatment of uncertainty.

Convert each adopted pattern into a check that can pass or fail. “Make it look like the reference” is not an acceptance criterion.

## Comparison matrix

Compare references and the proposed artifact on:

- primary reader and job;
- explicit scope and non-scope;
- applicability and version boundaries;
- prerequisite completeness;
- explanation-to-action balance;
- positive, negative, and recovery verification;
- reference completeness and findability;
- troubleshooting depth;
- claim evidence and citations;
- visual teaching value;
- accessibility;
- maintenance and revision controls; and
- handoffs to related artifact classes.

Use the industry baseline in [industry-benchmark.md](industry-benchmark.md) when user-supplied examples omit an important dimension.

## Independence and originality

Never copy or closely imitate:

- prose, section copy, slogans, customer stories, or statistics;
- screenshots, diagrams, icons, artwork, or page compositions;
- proprietary names, commands, configuration values, or taxonomies;
- distinctive trade dress; or
- claims that apply only to the referenced product.

Use original target-project evidence and original examples. Cite external claims beside the claim. Keep short quotations exceptional and within license and copyright limits.

## Benchmark completion

The benchmark is ready when:

- every reference is inventoried and classed;
- relevant pages were actually inspected;
- adopted patterns have source citations and acceptance checks;
- product facts come only from target-project evidence;
- rejected patterns and reasons are recorded; and
- each applicable artifact plan names the adopted benchmark pattern IDs it will satisfy in `benchmark_pattern_ids`.
