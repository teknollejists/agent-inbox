# Recommended External Skills

These third-party skills are **not bundled** in this repository. They pair well with `agent-inbox`, `docsmith`, `check-repos`, `chatgpt-share-export`, and `security-code-review`.

| Skill | Why it's worth installing |
| --- | --- |
| **[`SlopMonster`](https://github.com/ItsssssJack/SlopMonster)** *(MIT)* | Strips AI slop, em-dashes, hype vocabulary, and robotic rhythm from docs and READMEs. `docsmith/scripts/prose_audit.py` already incorporates its scoring gate. |
| **[`kimhons/humanize`](https://github.com/kimhons/humanize)** *(MIT)* | Adds structural prose scoring (`inline_header_lists`, `boldface_overuse`, `fragmented_headers`, `title_case_headings`). `humanize_score.py` is vendored in `skills/docsmith/scripts/`. |
| **[`blader/humanizer`](https://github.com/blader/humanizer)** *(MIT)* | Reference editorial skill that removes corporate-speak and stiff LLM phrasing while matching a natural human voice. |
| **[`petergyang/no-ai-slop`](https://github.com/petergyang/no-ai-slop)** *(MIT)* | Catches 20+ specific AI writing tells with both audit-only and rewrite modes. Great for briefs and posts. |
| **`handoff`** *(Matt Pocock skills)* | Compacts a long session into a portable markdown handoff file for starting fresh in another harness, directory, or worktree. |
| **`caveman`** | Cuts token bloat with terse, answer-first replies that keep every technical fact. Pair with `caveman-review` and `caveman-commit`. |
| **`ponytail`** | Lightweight companion workflow skill commonly paired with `caveman` and multi-agent loops. |
| **`ui-ux-pro-max`** | Practical UI/UX design guidance for palettes and font pairings plus accessibility across stacks. |
| **`archify`** | Creates validated architecture, workflow, sequence, data-flow, and state diagrams as interactive standalone HTML with dark/light themes and image export. |
| **`design-taste-frontend`** | Strong art direction, plain copy, and responsive browser checks for distinctive web UIs or dashboards. |
| **`impeccable`** | Sharp UX critique with visual polish for existing product interfaces. |
| **`diagnosing-bugs`** | Disciplined root-cause loop for stubborn bugs and performance regressions. |
| **`tdd`** / **`code-review`** | Test-first implementation loop and dual-axis (standards + spec) branch/PR review. |

> Install external skills from their upstream authors so you get the latest versions and respect their licenses.
