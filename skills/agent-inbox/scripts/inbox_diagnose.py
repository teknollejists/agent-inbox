"""Read-only troubleshooting with local ThinkingCap. No cloud fallback."""
from __future__ import annotations

import argparse
import http.client
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from inbox_local import LOG_TASK, diagnose, excerpt, local_endpoint
from inbox_run import ID, git, record, require

DIFF_TASK = ("Review this Git diff for the most likely concrete correctness regression. "
             "Cite the changed file and hunk, trigger, effect and a focused test. "
             "If no defect is supported, say so.")
CARD_TASK = ("Use this task card and its latest feedback to identify the reported symptom, "
             "a plausible cause and one targeted check. No failed gate log was available. "
             "If no symptom is described, give a focused validation step instead.")


def sample(path, limit=16000):
    require(path.is_file(), f"Missing or non-regular file: {path}")
    with path.open("rb") as src:
        return excerpt(src, limit)


def card_source(card, state):
    latest = None
    ledger = state / "usage.jsonl"
    if ledger.is_file():
        with ledger.open(encoding="utf8") as rows:
            for line in rows:
                row = json.loads(line)
                if row.get("card") == card and row.get("action") in ("start", "gate", "handback"):
                    latest = row

    files = [p for p in Path(".agent-inbox/tasks").glob(f"{card}*.md")
             if p.stem == card or p.stem.startswith(card + "-")]
    require(len(files) <= 1, f"Ambiguous card {card}")
    failed = latest and latest["action"] == "gate" and latest["exit_code"] != 0
    if failed:
        log = Path(latest["log"]).resolve()
        require(log.parent == state.resolve() and log.name.startswith(card + "-") and log.suffix == ".log",
                "Unexpected gate log path")
        data, clipped = sample(log, 12000 if files else 16000)
        if files:
            context, shorter = sample(files[0], 4000)
            data = b"Gate log:\n" + data + b"\nCard context:\n" + context
            clipped |= shorter
        return data, clipped, LOG_TASK, f"{card} failed gate {log.name}"

    require(files, f"No open card or current failed gate for {card}")
    data, clipped = sample(files[0])
    return data, clipped, CARD_TASK, f"{card} card only (no current failed gate)"


def diff_source():
    root = git("rev-parse", "--show-toplevel")
    with tempfile.TemporaryFile() as tmp:
        subprocess.run(["git", "-C", root, "diff", "--no-ext-diff", "--no-textconv",
                        "--no-color", "HEAD", "--", ".", ":(exclude).agent-inbox/**"],
                       stdout=tmp, check=True)
        data, clipped = excerpt(tmp)
    return data, clipped, DIFF_TASK, "tracked working tree vs HEAD"


def main():
    parser = argparse.ArgumentParser(prog="agent-inbox-diagnose", description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("card", nargs="?", help="Card ID, e.g. UI-142 (latest gate failure or open card)")
    modes.add_argument("--log", type=Path, help="Build or test log, including outside a repo")
    modes.add_argument("--diff", action="store_true", help="Combined staged and unstaged tracked changes")
    args = parser.parse_args()
    if args.card:
        require(re.fullmatch(ID, args.card), "Expected PREFIX-123")
        state = Path(git("rev-parse", "--absolute-git-dir")) / "inbox-run"
        root = Path(git("rev-parse", "--show-toplevel"))
        require(root.resolve() == Path.cwd().resolve(), "Run card diagnosis from the repository root")
        data, clipped, task, label = card_source(args.card, state)
    elif args.diff:
        data, clipped, task, label = diff_source()
    else:
        data, clipped = sample(args.log)
        task, label = LOG_TASK, str(args.log)

    if not data.strip():
        print(f"{label}: empty. No model call.")
        return
    require(b"\x00" not in data, "Expected text input")
    print(f"Local diagnosis only • {label}" + (" • middle omitted" if clipped else ""), flush=True)
    hint, usage = diagnose(data, task, max_tokens=2048)
    if args.card:
        state.mkdir(exist_ok=True)
        record(state, args.card, "diagnosis", model=local_endpoint()[0], prompt_tokens=usage.get("prompt_tokens"),
               completion_tokens=usage.get("completion_tokens"))
    require(hint.strip(), "ThinkingCap returned no diagnosis. Try a smaller excerpt.")
    print("".join(c for c in hint.strip()[:1200] if c.isprintable() or c == "\n"))
    if usage:
        print(f"Local tokens: {usage.get('prompt_tokens', '?')} input, "
              f"{usage.get('completion_tokens', '?')} output", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError,
            TypeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Diagnosis failed: {exc}")
