#!/usr/bin/env python3
"""Convert a harvest.js JSON dump into markdown + downloaded images."""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path


def turn_n(rec: dict) -> int:
    m = re.search(r"turn-(\d+)", rec.get("turn") or "")
    return int(m.group(1)) if m else 0


def slugify(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (title or "chatgpt-share").lower()).strip("-")
    return s or "chatgpt-share"


def heading(role: str) -> str:
    r = (role or "unknown").strip().lower()
    if r == "user":
        return "User"
    if r == "assistant":
        return "Assistant"
    return r.title()


def download(url: str, dest: Path) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            dest.write_bytes(resp.read())
        return dest.stat().st_size > 0
    except Exception as exc:  # noqa: BLE001 — report and keep going
        print(f"image download failed: {dest.name}: {exc}", file=sys.stderr)
        return False


def main() -> int:
    if len(sys.argv) != 3:
        print(
            "usage: to_markdown.py <harvest.json> <output.md>",
            file=sys.stderr,
        )
        return 2

    src = Path(sys.argv[1]).expanduser()
    out = Path(sys.argv[2]).expanduser()
    data = json.loads(src.read_text(encoding="utf-8"))

    if data.get("error") and not data.get("turns"):
        print(data["error"], file=sys.stderr)
        return 1

    title = data.get("title") or "ChatGPT share"
    url = data.get("url") or ""
    turns = list(data.get("turns") or [])
    images = {turn_n(i): i for i in (data.get("imageTurns") or [])}

    merged: list[dict] = []
    seen = set()
    for t in turns:
        n = turn_n(t)
        seen.add(n)
        merged.append(t)
    for n, img in images.items():
        if n not in seen:
            merged.append(
                {
                    "role": img.get("role") or "assistant",
                    "turn": img.get("turn") or f"conversation-turn-{n}",
                    "text": "",
                    "_image": img,
                }
            )
            seen.add(n)
    merged.sort(key=turn_n)

    asset_dir = out.with_suffix("")
    asset_rel = asset_dir.name
    lines = [
        f"# {title}",
        "",
        f"Source: {url}" if url else "Source: (unknown)",
        "Raw export of a shared ChatGPT conversation. Harvested from the live "
        "share page via scroll + DOM extraction. Do not treat this file as an analysis.",
        "",
        "---",
        "",
    ]

    for rec in merged:
        n = turn_n(rec)
        lines.append(f"## Turn {n} — {heading(rec.get('role') or '')}")
        lines.append("")
        img = rec.get("_image") or images.get(n)
        if img and not (rec.get("text") or "").strip():
            alt = img.get("alt") or "Generated image"
            fname = f"turn-{n}-{slugify(alt)}.png"
            dest = asset_dir / fname
            ok = download(img["src"], dest) if img.get("src") else False
            if ok:
                lines.append(f"![{alt}]({asset_rel}/{fname})")
            elif img.get("src"):
                lines.append(f"![{alt}]({img['src']})")
            else:
                lines.append(f"*{alt}*")
            lines.append("")
            lines.append(f"*{alt}*")
            lines.append("")
            continue
        lines.append(rec.get("text") or "")
        lines.append("")

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    present = sorted(turn_n(t) for t in merged)
    missing = []
    if present:
        missing = [i for i in range(present[0], present[-1] + 1) if i not in set(present)]
    print(
        f"wrote {out} turns={len(merged)} missing={missing or 'none'} "
        f"images={len(images)}"
    )
    return 0 if not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
