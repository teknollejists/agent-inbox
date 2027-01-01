"""Event-bound local packets. Read repository objects without checking out or executing project code."""
from __future__ import annotations

import json
import posixpath
from urllib.parse import unquote
import tempfile
import shutil
import http.client
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from inbox_context import CODE, SKIP, digest, graph_neighbors
from inbox_local import diagnose, local_endpoint
from inbox_suggest import write

VERSION = 1
CARD = re.compile(r"[A-Z][A-Z0-9]*-\d+[a-z]?")
BASE = re.compile(r"(?i)\b(?:against|based on|base(?:[ -](?:sha|commit|revision))?|off|at commit|on commit)"
                  r"\s*(?:[:=]|is\b)?\s*[`'\"]?([a-f0-9]{7,40})\b")
EXT = CODE | {".cs", ".ps1", ".psm1", ".cjs", ".mjs", ".kts", ".md", ".sql", ".html", ".css"}
PATH = re.compile(r"(?<![\w./-])(?:[\w@+.-]+/)+(?:[\w@+.-]+)?|(?<![\w./-])[\w@+-]+\.[a-zA-Z0-9]+")
DECL = re.compile(r"^\s*(?:(?:export|public|sealed|static|private|internal|async|override|open|final)\s+)*"
                  r"(?:func(?:\s*\([^)]*\))?|class|type|const|var|def|function|fun|let|struct|interface)\s+([\w-]+)", re.I)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def git(repo, *args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=repo, timeout=40,
                                   stderr=subprocess.DEVNULL, env=dict(os.environ, LC_ALL="C", GIT_NO_LAZY_FETCH="1"))


def parse_modes(config):
    """The resolved worker ID is the only selector. Unlisted lanes keep advisory behavior."""
    modes = {}
    for row in config.splitlines():
        key, sep, value = row.partition("=")
        key = key.strip()
        if key not in ("preprocess_required", "preprocess_off"):
            continue
        require(sep, f"missing '=' after {key}")
        mode = key.removeprefix("preprocess_")
        for raw in value.split(","):
            lane = raw.strip()
            if not lane:
                continue
            require(re.fullmatch(r"[A-Za-z0-9._-]+", lane), f"invalid lane in {key}")
            require(lane not in modes or modes[lane] == mode, f"conflicting preprocessing modes for {lane}")
            modes[lane] = mode
    return modes


def lane_modes(box):
    path = box / "config"
    return parse_modes(path.read_text(encoding="utf8")) if path.exists() else {}


def required(box):
    return {lane for lane, mode in lane_modes(box).items() if mode == "required"}


def snapshot(ev, lane):
    from inbox_dispatch import parse_event, load_routes
    box = ev.parents[2]
    repo = box.parent
    state = repo / ".git/inbox-run"
    fields = parse_event(ev)
    card = fields.get("Card", "")
    require(CARD.fullmatch(card), "missing or invalid card ID")
    require(ev.is_file() and not ev.is_symlink() and fields.get("ID") == ev.stem, "event ID mismatch")
    target = fields["To"]
    require(load_routes(box).get(target, target) == lane, "route changed")
    profile = json.loads((state / "herdr-profile.json").read_text(encoding="utf8"))
    policy = profile["worktree_assist"]
    require(policy["context"] == "local" and lane != policy["lead"], "local worker policy required")
    paths = [p for p in (box / "tasks").glob(card + "*.md")
             if p.stem == card or p.stem.startswith(card + "-")]
    require(len(paths) == 1 and paths[0].is_file() and not paths[0].is_symlink(), "need one canonical task")
    text = paths[0].read_text(encoding="utf8")
    board = (box / "STATUS.md").read_text(encoding="utf8")
    message = fields.get("Message", "")
    require(text.strip() and board.strip() and message.strip(), "empty task, board or request")
    # Only use assignment references, never historical mentions or a recovery checkout's HEAD.
    refs = BASE.findall(message)
    if not refs:
        refs = re.findall(r"(?im)^[- *]*base(?: sha| commit)?:[ *`]*([a-f0-9]{7,40})\b", text.split("\n## ")[0])
    require(refs and all(max(refs, key=len).lower().startswith(x.lower()) for x in refs),
            "need one unambiguous base SHA in event or card Base field")
    ref = max(refs, key=len).lower()
    try:
        base = git(repo, "rev-parse", "--verify", ref + "^{commit}").decode().strip()
    except subprocess.CalledProcessError as exc:
        raise ValueError("unknown or ambiguous assigned revision " + ref) from exc
    require(base.startswith(ref) and re.fullmatch("[0-9a-f]{40,64}", base), "invalid base")
    model, port = local_endpoint(box)
    key = digest(json.dumps([VERSION, lane, fields, paths[0].name, text, board, base, model, port, policy,
                             worktrees(repo, message), lane_modes(box).get(lane)], sort_keys=True).encode())
    return key, card, base, message, text, board, model


def board_extract(board, card):
    # Keep complete sentences from the opening update, plus relevant board rows.
    first = board.strip().split("\n", 1)[0]
    if len(first) > 1000:
        sentences = re.split(r"(?<=[.!?])\s+", first)
        first = ""
        for part in sentences:
            if len(first) + len(part) > 1000:
                break
            first = (first + " " + part).strip()
    matches = [line for line in board.splitlines() if re.search(rf"\b{re.escape(card)}\b", line)
               and line != first and len(line) <= 1200]
    return "\n".join([first, *matches[:3]]).strip() or "See canonical STATUS.md (no short matching row)."


def tree(repo, base):
    result = {}
    for entry in git(repo, "ls-tree", "-rz", base).decode(errors="replace").split("\0"):
        if not entry.startswith("100"):
            continue
        meta, name = entry.split("\t", 1)
        p = Path(name)
        if (p.suffix.lower() in EXT and not SKIP.intersection(p.parts)
                and not any(x.startswith(".") for x in p.parts)
                and re.fullmatch(r"[\w@+ ./-]+", name)):
            result[name] = meta.split()[2]
    return result


def inventory(repo, base, text, files):
    """Index lexical declaration candidates separately from numbered receiver types."""
    block = re.split(r"(?i)included paths[^\n]*\n", text)
    require(len(block) == 2, "inventory needs an Included paths section")
    scope = re.split(r"(?im)^\s*(?:- \*\*verified baseline|## )", block[1])[0]
    roots = list(dict.fromkeys(x for x in re.findall(r"`([\w@+./-]+)`", scope)
                               if x.endswith("/") or (("/" in x or x in files) and Path(x).suffix.lower() in EXT)))
    require(roots and all(any(f == r or (r.endswith("/") and f.startswith(r)) for f in files)
                          for r in roots), "unresolved inventory roots")
    candidates = [f for f in files if (f.endswith(tuple(EXT - {".md"}))
                  and any(f == r or (r.endswith("/") and f.startswith(r)) for r in roots))]
    # No model sampling here. Search all matching tracked source at the exact commit.
    result = subprocess.run(["git", "--no-replace-objects", "-c", "grep.threads=2", "grep", "-InE",
                             "[A-Za-z]{2,}[_-]?[0-9]{3}", base, "--", *roots],
                            cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60,
                            env=dict(os.environ, LC_ALL="C", GIT_NO_LAZY_FETCH="1"))
    require(result.returncode == 0, "inventory scan failed or empty")
    prefixes = {m[1] for folder in ("tasks", "done") for p in (repo / ".agent-inbox" / folder).glob("*.md")
                if (m := re.match(r"([A-Z][A-Z0-9]*)-\d+", p.name))}
    prefixes.update(re.findall(r"(?i)`([a-z]{2,})\d{3}", text))
    require(prefixes, "missing ticket vocabulary")
    numbered = re.compile(r"(?:" + "|".join(sorted(prefixes)) + r")[_-]?\d{3}", re.I)
    declarations, related = {}, {}
    allowed = set(candidates)
    for row in result.stdout.decode(errors="replace").splitlines():
        _, path, line, src = row.split(":", 3)
        if path not in allowed or src.lstrip().startswith(("//", "#", "*", "/*")):
            continue
        if len(src) > 8000:
            continue
        d = DECL.match(src)
        if not d and path.endswith(".go"):
            d = re.match(r"^\s+([\w]+)\s+(?=[=\w*\[<])", src)
        if d and numbered.search(d[1]):
            declarations.setdefault(path, []).append((line, d[1]))
        elif d and path.endswith(".go") and src.startswith("func ("):
            receiver = src.split(")", 1)[0]
            match = re.search(r"[a-zA-Z_]\w*\d{3}\w*", receiver)
            if match and numbered.search(match[0]):
                related.setdefault(path, []).append((line, match[0] + "." + d[1]))
    names = {name for rows in declarations.values() for _, name in rows}
    require(names, "no candidate declarations")
    def group(path):
        if path.endswith(".go"):
            return "Go tests" if path.endswith("_test.go") else "Go production"
        if path.endswith((".kt", ".kts")):
            return "Kotlin"
        return "Harness"
    headings = []
    bounds = {"Go production": r"production files\s*\((\d+) declarations",
              "Go tests": r"test files\s*\((\d+) declarations",
              "Kotlin": r"Kotlin[^\n]*?\((\d+) class declarations",
              "Harness": r"Harness[^\n]*?\((\d+) declarations"}
    for example in re.findall(r"`([a-zA-Z_]\w*\d{3}[a-zA-Z_]\w*)`", text):
        if numbered.search(example):
            require(example in names, "missing declaration example: " + example)
    for label in ("Go production", "Go tests", "Kotlin", "Harness"):
        paths = [p for p in declarations if group(p) == label]
        count = sum(len(declarations[p]) for p in paths)
        receivers = sum(len(rows) for p, rows in related.items() if group(p) == label)
        baseline = re.search(bounds[label], text.replace("`", ""))
        summary = f"{label}: {count} candidates in {len(paths)} files, {receivers} related methods"
        if baseline:
            minimum = int(baseline[1])
            if count < minimum:
                # Do not count receiver uses as declarations. Check for historical
                # changes instead of trusting totals from a different revision.
                old = re.search(r"(?i)verified baseline[^\n]*?`([a-f0-9]{7,40})`", text)
                require(count and old and not base.startswith(old[1]), f"{label} below baseline: {summary}")
                changed = git(repo, "diff", "--no-ext-diff", "--no-textconv", "-M100%", "--diff-filter=ACDMT",
                              "--name-only", old[1], base, "--", *roots).decode().splitlines()
                require(not any(group(p) == label for p in changed), f"{label} below baseline with changed sources")
                summary += " (count differs, source content unchanged since historical baseline)"
            summary += f" (card baseline {minimum}, reconcile differences)"
        headings.append(summary)
    listing = ["Lexical inventory at " + base, "Scope: " + ", ".join(roots),
               f"{len(candidates)} source files searched. Verify candidates before renaming. "
               "Counts include possible false positives, embedded code and duplicate build variants.", *headings]
    for path, rows in declarations.items():
        listing.append(path + "\n" + " ".join(f"{n}:{name}" for n, name in rows))
    listing.append("Related methods on numbered receiver types (method names may be clean)")
    for path, rows in related.items():
        listing.append(path + "\n" + " ".join(f"{n}:{name}" for n, name in rows))
    return "\n".join(listing), list(declarations), headings


def select(files, request, text):
    """Prefer named files, then scoped names matching the request. Do not guess outside scope."""
    refs = list(dict.fromkeys(PATH.findall(request + "\n" + text)))
    direct = [x for x in refs if x in files]
    names = {x for x in refs if "/" not in x}
    roots = tuple(x for x in refs if x.endswith("/") and not x.startswith((".", "/")))
    terms = set(re.findall(r"[a-z]{4,}", request.lower()))
    ranked = []
    for path in files:
        p = Path(path)
        if p.name in names or path.startswith(roots):
            hits = len(terms.intersection(re.findall(r"[a-z]{4,}", p.stem.lower())))
            ranked.append((p.name not in names, -hits, len(path), path))
    return list(dict.fromkeys(direct + [x[-1] for x in sorted(ranked)]))[:10]


def worktrees(repo, message):
    wanted = set(re.findall(r"(?<![\w./-])\.worktrees/[\w.-]+", message))
    if not wanted:
        return {}
    refs = {}
    for entry in git(repo, "worktree", "list", "--porcelain", "-z").decode().split("\0\0"):
        fields = dict(line.split(" ", 1) for line in entry.split("\0") if " " in line)
        if "worktree" not in fields:
            continue
        for name in wanted:
            if fields["worktree"] == str(repo / name):
                refs[name] = fields["HEAD"]
    return dict(sorted(refs.items()))


def comparisons(repo, base, message, files):
    if not re.search(r"(?i)\b(merged?|unmerged|reconcil\w*|compare|diff)\b", message):
        return "", []
    refs = worktrees(repo, message)
    require(len(refs) == len(set(re.findall(r"(?<![\w./-])\.worktrees/[\w.-]+", message))),
            "missing named comparison worktree")
    lines, selected = [], []
    if refs:
        lines.append("Ancestry and byte equality alone cannot establish feature presence. "
                     "Content can be integrated later via squash, reimplementation or conflict resolution.")
    for name, other in refs.items():
        common = git(repo, "merge-base", base, other).decode().strip()
        lines.append(f"Registered {name} HEAD {other}, merge base {common}, "
                     f"ancestor of assigned commit: {other == common}. Committed content only.")
        lines.append(git(repo, "log", "-5", "--format=%h %s", common + ".." + other).decode(errors="replace"))
        other_files = tree(repo, other)
        paths = git(repo, "diff", "--no-ext-diff", "--name-only", "-z", common, other).decode().split("\0")
        important = []
        for path in paths:
            if path not in files or Path(path).suffix.lower() not in CODE:
                continue
            oid = other_files.get(path)
            status = "identical" if files[path] == oid else "differs"
            lines.append(f"{path}: {status} vs {base[:12]}")
            selected.append(path)
            if status == "differs" and "test" not in path.lower():
                important.append(path)
        if important:
            lines.append("Short non-test diffs, worktree commit to assigned commit:")
            for path in important[:60]:
                diff = git(repo, "diff", "-U0", "--no-ext-diff", "--no-textconv", other, base, "--", path)
                if len(diff) <= 900:
                    lines.append(diff.decode(errors="replace"))
        require(len(lines) <= 500, "comparison scope too large")
    if selected:
        lines.append("Assigned-base history for affected paths:")
        lines.append(git(repo, "log", "-8", "--format=%h %s", base, "--", *sorted(set(selected))).decode(errors="replace"))
    return "\n".join(lines), list(dict.fromkeys(selected))


def documentation(repo, base, message, text, files):
    roots = [x for x in PATH.findall(text) if x.endswith("/") and x.startswith("docs/")]
    if not roots or not re.search(r"(?i)\b(doc|docs|manual|screenshots?|documentation)\b", message):
        return ""
    paths = git(repo, "ls-tree", "-rz", "--name-only", base, "--", *sorted(set(roots))).decode().split("\0")
    pages = [p for p in paths if p.endswith(".md") and p in files]
    images = [p for p in paths if p.lower().endswith((".png", ".jpg", ".webp", ".jpeg"))]
    manifests = [p for p in paths if p.endswith("provenance.json")]
    lines = [f"Documentation inventory at {base}: {len(pages)} Markdown files, "
             f"{len(images)} images, {len(manifests)} provenance manifests."]
    for card in sorted(set(re.findall(r"\b[A-Z]+-\d+[a-z]?\b", message)))[:5]:
        commits = git(repo, "log", "--fixed-strings", "--grep=" + card, "-3", "--format=%H %s", base).decode(errors="replace")
        for row in commits.splitlines():
            sha = row.split()[0]
            changes = git(repo, "diff-tree", "-r", "--no-commit-id", "--name-status",
                          sha, "--", *sorted(set(roots))).decode(errors="replace")
            lines.append(row + " (docs scope): " + (changes[:1000] or "no changed paths"))
    if re.search(r"(?i)image|screenshot", message):
        links, missing = [], []
        tracked = set(git(repo, "ls-tree", "-rz", "--name-only", base).decode().split("\0"))
        for path in pages:
            if int(git(repo, "cat-file", "-s", files[path])) > 1000000:
                raise ValueError("documentation page exceeds audit limit")
            source = git(repo, "cat-file", "blob", files[path]).decode(errors="replace")
            for link in re.findall(r"!\[[^\]]*\]\(([^)\s]+)", source):
                if link.startswith(("https:", "http:", "data:")):
                    continue
                target = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(link.split("#")[0])))
                links.append(path + " -> " + target)
                if target not in tracked:
                    missing.append(links[-1])
        lines.append(f"Markdown image references: {len(links)}, missing targets: {len(missing)}. "
                     "Link presence alone does not prove screenshot freshness.")
        lines.extend("Missing " + row for row in missing)
        lines.extend(links)
    lines.extend(manifests)
    lines.extend(pages)
    return "\n".join(lines)


def evidence(repo, base, message, text, folder, meta):
    files = tree(repo, base)
    symbol_task = re.search(r"(?i)\b(symbols?|declarations?|identifiers?)\b", message)
    exhaustive = re.search(r"(?i)\b(inventory|list|enumerate|map|all)\b", message)
    listing, facts = "", ""
    if symbol_task and exhaustive:
        require(re.search(r"(?i)(?:ticket|card)[ /-]*(?:ID|prefix)", message + "\n" + text),
                "no complete extractor for this symbol inventory")
        listing, matches, summary = inventory(repo, base, text, files)
        write(folder / "inventory.md", listing + "\n")
        meta["inventory"] = summary
        # Give the model examples across languages. The full list goes to the worker separately.
        chosen = list(dict.fromkeys(next(p for p in matches if Path(p).suffix == ext)
                                    for ext in sorted({Path(p).suffix for p in matches})))
        chosen = list(dict.fromkeys(chosen + matches))[:12]
    else:
        require(not re.search(r"(?i)\b(?:packet.only|only (?:the )?(?:compact )?(?:preprocessed )?packet)\b", message),
                "packet-only request needs a complete extractor")
        comparison, paths = comparisons(repo, base, message, files)
        docs = documentation(repo, base, message, text, files)
        facts = (comparison + "\n" + docs).strip()
        terms = set(re.findall(r"[a-z]{4,}", text.lower()))
        ranked = sorted(paths, key=lambda x: ("test" in x.lower(),
                        -len(terms.intersection(re.findall(r"[a-z]{4,}", Path(x).stem.lower()))), x))
        chosen = list(dict.fromkeys(select(files, message, text) + ranked))[:32]
        if docs:
            indexes = [p for p in files if p.startswith("docs/") and "coverage" in p.lower()
                       and any(p.startswith(r) for r in PATH.findall(text) if r.endswith("/"))]
            chosen = list(dict.fromkeys(indexes[:3] + chosen))
        if facts:
            write(folder / "facts.md", facts + "\n")
            meta["facts"] = True
    blobs = {}
    snippets = []
    terms = re.findall(r"`([a-zA-Z_]\w{7,})`", text)
    for name in chosen:
        oid = files[name]
        if int(git(repo, "cat-file", "-s", oid)) > 1000000:
            continue
        raw = git(repo, "cat-file", "blob", oid)
        if not raw.strip() or b"\0" in raw:
            continue
        blobs[name] = raw
        content = raw.decode(errors="replace")
        mark = re.search(r"(?m)^.*?\b[a-zA-Z_]+\d{3}\w*.*$", content) if listing else None
        pos = mark.start() if mark else next((content.index(t) for t in terms if t in content), 0)
        start = content.rfind("\n", 0, max(0, pos - 150)) + 1
        size = 800 if len(chosen) > 12 else 1250
        cut = content[start:start+size]
        if len(content) > start+size:
            cut = (cut.rpartition("\n")[0] or cut) + "\n[excerpt ends]"
        snippets.append(f"{name} (excerpt)\n{cut}")
    require(blobs, "no scoped source evidence at assigned base")
    meta["files"] = list(blobs)
    graph = ""
    try:
        with tempfile.TemporaryDirectory() as tmp:
            graph, meta["graph"] = graph_neighbors(Path(tmp), list(blobs), [], blobs=blobs)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        meta["graph"] = type(exc).__name__
    write(folder / "graph.md", graph or "No graph edges returned: " + meta["graph"])
    details = ("\n\nFull lexical index (inventory.md)\n" + listing) if listing else ""
    write(folder / "sources.md", "\n\n".join(snippets))
    return facts + "\n" + graph + details + "\n\n" + "\n\n".join(snippets)


def build(ev, lane, folder, meta):
    repo = ev.parents[3]
    key, card, base, message, text, board, model = snapshot(ev, lane)
    meta.update(signature=key, card=card, base=base, model=model)
    update = board_extract(board, card)
    header = (f"# {card} · {lane} · {ev.stem}\nAssigned source commit: {base}\n"
              "Verify the exact event, owner and holds. This packet grants no authority.\n\n"
              f"## Exact request\n{message}\n\n## STATUS.md (selected context)\n{update}\n")
    require(len(header) + len(text) <= 48000, "request and card exceed local packet limit")
    write(folder / "request.md", header + "\n## Canonical card\n" + text)
    context = evidence(repo, base, message, text, folder, meta)
    task = ("You are the local context preparer, not the implementer or assignment approver. "
            "Answer only whether there is concrete evidence to begin the requested slice. "
            "First line READY or BLOCKED. Then cite at least one supplied source filename verbatim, "
            "summarize useful evidence and name uncertainties. The worker receives the full card and "
            "all attached evidence. Access to more source is allowed unless the event forbids it. "
            "This replaces preview. Authority and holds are independently checked. "
            "Never infer missing features from Git ancestry. Never claim a lexical index proves semantics.")
    data = (header + "\nCanonical card\n" + text + "\nSource evidence\n" + context).encode()
    require(len(data) <= 160000, "evidence too large for a single local review")
    for attempt in (1, 2):
        hint, usage = diagnose(data, task, max_tokens=2048)
        write(folder / f"qwen-{attempt}.md", hint)
        for name in ("prompt_tokens", "completion_tokens"):
            meta[name] = meta.get(name, 0) + int(usage.get(name) or 0)
        grounded = any(Path(f).name in hint for f in meta["files"])
        verdict = hint.strip().strip("*# ").upper()
        require(not verdict.startswith("BLOCKED"), "local model flagged insufficient evidence")
        if re.match(r"^READY\b", verdict) and len(hint.strip()) >= 60 and grounded:
            break
        task += " Include the exact filename " + meta["files"][0] + " and a concrete observation."
    else:
        raise ValueError("insufficient or ungrounded local handoff after two attempts")
    body = header + f"\n## Local analysis ({model}, advisory)\n{hint}\n"
    if "inventory" in meta:
        body += "\nFull lexical evidence is in sibling inventory.md.\n" + "\n".join(meta["inventory"]) + "\n"
    if meta.get("facts"):
        body += "\nSee sibling facts.md for assigned-base evidence and comparisons.\n"
    body += "\nSource excerpts: sources.md. Graphify: graph.md (" + meta["graph"] + ").\n"
    body += "\n\n## Canonical card (complete)\n" + text
    require(snapshot(ev, lane)[0] == key, "inputs changed during preparation")
    write(folder / "packet.md", body)
    meta.update(source="qwen", status="ready", artifacts={p.name: digest(p.read_bytes())
                for p in folder.glob("*.md")})


def archive(box):
    return box.parent / ".git/inbox-run/preflight"


def retention(box):
    config = (box / "config").read_text(encoding="utf8")
    match = re.search(r"(?m)^preprocess_keep_days=(.*)$", config)
    days = int(match[1]) if match else 7
    require(1 <= days <= 365, "invalid preprocess_keep_days")
    return days


def prune(box):
    root = archive(box)
    if not root.is_dir() or root.is_symlink():
        return
    days = retention(box)
    cutoff = time.time() - days * 86400
    for folder in root.glob("attempt-*"):
        if folder.is_symlink() or not folder.is_dir() or folder.stat().st_mtime >= cutoff:
            continue
        manifest = folder / "manifest.json"
        if manifest.is_file() and not manifest.is_symlink():
            try:
                meta = json.loads(manifest.read_text(encoding="utf8"))
                if meta.get("format") == "agent-inbox-preflight" and meta["time"] < cutoff:
                    shutil.rmtree(folder)
            except (AttributeError, ValueError, OSError, KeyError, TypeError):
                continue


def generate(ev, lane):
    root = archive(ev.parents[2])
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not root.is_symlink(), "invalid archive directory")
    folder = Path(tempfile.mkdtemp(dir=root, prefix="attempt-" + time.strftime("%Y%m%d-%H%M%S-")))
    meta = dict(format="agent-inbox-preflight", event=ev.name, lane=lane, time=time.time(), status="held",
                version=VERSION)
    write(folder / "manifest.json", json.dumps(dict(meta, status="preparing")) + "\n")
    try:
        build(ev, lane, folder, meta)
    except (ValueError, OSError, KeyError, IndexError, TypeError, http.client.HTTPException,
            subprocess.SubprocessError) as exc:
        meta["reason"] = str(exc)[:200] if isinstance(exc, ValueError) else type(exc).__name__
        meta["status"] = "held"
    finally:
        meta["seconds"] = round(time.time() - meta["time"], 2)
        write(folder / "manifest.json", json.dumps(meta, indent=2) + "\n")
    return folder


if __name__ == "__main__":
    print(generate(Path(sys.argv[1]).absolute(), sys.argv[2]))
