---
name: chatgpt-share-export
description: >-
  Exports a ChatGPT shared conversation (chatgpt.com/share/...) to a local
  markdown file via Playwright extraction. Use when the user pastes a
  chatgpt.com/share URL, or asks to download, pull, scrape, save, or dump a
  ChatGPT conversation, chat, shared thread, or share link.
---

# ChatGPT share export

ChatGPT share pages use either:
1. **Octane (`lightweight-web`) DOM (current default):** No
   `[data-message-author-role]` or `conversation-turn-*` nodes exist in the
   DOM; instead, the full ordered `messages` array is embedded in
   `input[value*="sharedSource"]` (alongside `#octane-conversation-transcript`).
2. **Legacy virtualized DOM (`chatgpt.com/c/<id>` or older shares):** Only a
   handful of turns exist in the DOM at once and scroll-sweep harvesting is
   required.

[scripts/harvest.js](scripts/harvest.js) handles **both** automatically (Octane
first, legacy scroll-sweep fallback second). Never screenshot or copy only the
visible window and call it done.

Do **not** interpret, summarize, or rewrite the conversation unless the user
asks after the file exists.

## Output path

1. User-specified path wins.
2. Else `docs/research/<slug>.md` if that directory exists.
3. Else `docs/<slug>.md` if `docs/` exists.
4. Else `./<slug>.md`.

Slug from the page title: lowercase, hyphens, no punctuation. Put generated
images in a sibling directory named after the slug.

## Multi-agent concurrency (isolated browser instances)

Multiple agents often need this skill simultaneously. **Never** block on or
contend over a shared persistent browser profile (`--user-data-dir`) or a fixed
temp JSON filename:

- **Launch / use an isolated browser instance per agent run** whenever running
  concurrently or when a shared persistent Playwright MCP profile is
  locked (`"Browser is already in use"`):
  - Public `chatgpt.com/share/...` links do **not** require login cookies.
  - Spawn your own isolated instance instead of waiting on a shared lock:
    - Via Playwright MCP CLI / ad-hoc MCP config: pass `--isolated` (in-memory
      ephemeral profile) or a unique per-run `--user-data-dir` (e.g.
      `/tmp/pw-chatgpt-<share-id>-$$`), and clean up the temp dir afterward.
    - Or fall back to an unused configured MCP browser (e.g. `playwright-firefox`
      if `playwright-chrome` is busy/locked), or spawn an isolated headless/headed
      Playwright MCP / Node runner pinned to a unique temp profile directory.
- **Always use a per-share / per-run JSON filename** (e.g.
  `chatgpt-share-<share-id>-<pid>.json`) so parallel exports never overwrite each
  other's harvest file.
- **Workspace root restriction:** Newer `@playwright/mcp` rejects
  `$HOME/.playwright-mcp/...` unless `--allow-unrestricted-file-access` is set,
  restricting `filename` to `<workspace>/.playwright-mcp/`. Write to
  `.playwright-mcp/chatgpt-share-<share-id>.json`, convert it, copy the JSON to
  `$HOME/.playwright-mcp/` if desired, and **`rm -rf .playwright-mcp` inside the
  repo** before finishing so git stays clean.

## Workflow

Copy this checklist and complete every item:

```
- [ ] Isolated Playwright browser ready (MCP or per-run instance; never collide on shared profile lock)
- [ ] Share URL opened and title present
- [ ] Harvest evaluate wrote JSON to unique per-share filename
- [ ] Turn count matches source (rowCount == count on Octane; 1..maxTurn complete on legacy)
- [ ] Images downloaded next to the markdown (signed URLs expire in hours)
- [ ] Markdown written; transient repo `.playwright-mcp/` removed; report path + counts only
```

### 1. Open the share page

Use an isolated Playwright browser instance (or your session's Playwright MCP
Chrome/Firefox; if locked by another agent, switch to an alternate server or
launch an isolated instance with `--isolated` / unique temp `--user-data-dir`).
Discover lazy MCP tool schemas first if needed.

```
browser_navigate → https://chatgpt.com/share/<id>
browser_wait_for  time=3
```

Logged-out share pages work. Do not log in unless the share is gated.

`chatgpt.com/c/<id>` (non-share) only works if a dedicated browser session is
already logged in as the owner. If you land on a login wall or anti-bot gate,
stop and report the block to the user.

### 2. Harvest via evaluate

Read [scripts/harvest.js](scripts/harvest.js). Pass the **entire file** as
`browser_evaluate` `function`. Set `filename` to a unique per-share path allowed
by your MCP roots:

```
.playwright-mcp/chatgpt-share-<share-id>.json
```

*(If your Playwright MCP allows `$HOME/.playwright-mcp/`, you can write there
directly instead.)* Do **not** write evaluate output to `/tmp` via MCP
`filename` — Playwright MCP rejects paths outside allowed workspace roots.

If Auto-review blocks the evaluate (saving a third-party chat), retry the
**exact same** call with `requestSmartModeApproval: true` and the block
reason. The user asked for this export; that is the approval case.

What the script does:
- **Octane shares:** Reads `input[value*="sharedSource"]` (`messages` array) and
  cross-checks `#octane-conversation-transcript` (`rowCount`), capturing clean
  markdown turns without depending on removed `[data-message-author-role]` nodes.
- **Legacy shares / `/c/` threads:** Scrolls the tallest scrollable container,
  collects `[data-message-author-role]` by `data-message-id` (longest text),
  clicks `Show more`, and captures image-only turns (`img[alt^="Generated image"]`).

### 3. Convert to markdown

```bash
python3 ~/.agents/skills/chatgpt-share-export/scripts/to_markdown.py \
  ".playwright-mcp/chatgpt-share-<share-id>.json" \
  "<output.md>"
```

*(Same script is also at `~/.cursor/skills/chatgpt-share-export/scripts/to_markdown.py`.)*

The script writes the markdown, inserts image-only turns in order, and
downloads images into `<stem>/`.

### 4. Verify & clean up before you stop

```bash
JSON_PATH=".playwright-mcp/chatgpt-share-<share-id>.json"
python3 -c "
import json, sys
from pathlib import Path
d = json.loads(Path(sys.argv[1]).read_text())
print('source', d.get('source'), 'count', d.get('count'), 'rowCount', d.get('rowCount'), 'maxTurn', d.get('maxTurn'))
print('images', len(d.get('imageTurns') or []))
print('show-more leftover', sum(1 for t in (d.get('turns') or []) if (t.get('text') or '').rstrip().endswith('Show more')))
" "$JSON_PATH"
```

If `.playwright-mcp/` was created inside a repository workspace, remove it after
converting (optionally saving the JSON to `$HOME/.playwright-mcp/` first):

```bash
mkdir -p "$HOME/.playwright-mcp" && cp "$JSON_PATH" "$HOME/.playwright-mcp/" && rm -rf .playwright-mcp
```

Done when:

- markdown exists at the chosen path
- every turn number from 1 to `maxTurn` is present (and `count == rowCount` on Octane)
- no harvested text still ends with `Show more`
- generated images are on disk (not just remote signed URLs)
- no transient `.playwright-mcp/` or temp `--user-data-dir` leftovers remain

If turns are missing after harvest, re-run evaluate (do not hand-edit gaps).

## Report to the user

Path, turn count, image count, source URL. No recap of what they talked about
unless the user asked to discuss it.

## Traps (do not rediscover)

- **Octane migration (2026):** `chatgpt.com/share/...` pages often have zero
  `[data-message-author-role]` and `conversation-turn-*` DOM nodes. Read
  `sharedSource.messages` + `#octane-conversation-transcript` via `harvest.js`.
- **Shared profile locks:** Reusing a single persistent browser profile across
  parallel agents triggers `"Browser is already in use"`. Launch an isolated
  browser instance (`--isolated` or unique temp `--user-data-dir`) and unique
  `chatgpt-share-<share-id>.json` filenames.
- **MCP file roots:** Playwright MCP rejects `filename` outside workspace roots
  unless `--allow-unrestricted-file-access` is set; stage under workspace
  `.playwright-mcp/` and delete it after converting to markdown.
- **Legacy visible DOM is ~8 turns:** Keep the scroll-sweep fallback for older
  or `/c/` pages where first-and-last turns stay mounted while middle unmounts.
- **Generated-image CDN URLs die the same day:** Download immediately via `to_markdown.py`.
