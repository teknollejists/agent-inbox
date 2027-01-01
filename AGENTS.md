# Working in this repository

Before each commit, follow the [documentation checklist](CONTRIBUTING.md).
Review the staged behavior against the README and affected guides. Update
examples and command help in the same change. Use the bundled
[Docsmith skill](skills/docsmith/SKILL.md) for substantial revisions.
Record the evidence and reader checks before marking a review complete.

Regenerate affected UI images with sample data. Have a human check privacy
and readability at publication size. Never use live workspace captures.
Keep private discussions and runtime records out of the commit.

Run `python3 -B tools/check_docs.py --staged`. Resolve any stale review,
screenshot or link before committing. The hook checks a copy of the index.
It never stages files. Preserve existing hooks when enabling it.
