# Install Docsmith

Build from the repository root:

```bash
bash build.sh docsmith
```

Install the resulting `dist/docsmith-skill.zip` with the skill installation mechanism supported by your agent. Keep `.docsmith/` project profiles and evidence in the target product repository; do not copy them into the reusable skill.

Docsmith's deterministic helper requires Python 3 and uses only the standard library.

Verify the source package before installing:

```bash
python3 -m unittest discover -s skills/docsmith/tests -v
python3 /path/to/skill-creator/scripts/quick_validate.py skills/docsmith
```

Initialize a target project only when you want durable Docsmith records:

```bash
python3 /path/to/docsmith/scripts/docsmith.py init /path/to/project
```

The skill will ask once for representative reference material when none is already supplied. References may be local files, URLs, manuals, guides, whitepapers, screenshots, documentation sites, or brand material. They guide structure and quality but never substitute for target-product evidence.

Projects initialized with Docsmith v0.1 should follow `references/migrating-v0.1.md` before running the v0.2 project validator.
