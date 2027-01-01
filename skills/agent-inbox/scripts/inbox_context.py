"""Derived local context. Never write generated summaries into the project."""
from __future__ import annotations

import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from inbox_local import diagnose, excerpt, local_endpoint

TASK = ("Prepare a coding worker brief. Cite relevant supplied paths or symbols, an existing "
        "pattern to reuse, one minimal implementation hint and a targeted test. State uncertainty. "
        "Do not assign work, change scope, or restate the card.")
SKIP = {".agent-inbox", "vendor", "node_modules", "target", "build", "dist", "graphify-out"}
CODE = set(".py .js .ts .jsx .tsx .go .rs .java .c .h .cpp .cs .vue .rb .sh .swift .kt .php .scala .zig".split())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(files):
    return {name: digest(Path(name).read_bytes()) if Path(name).is_file() else None for name in files}


def graph_neighbors(state, files, roots, *, blobs=None):
    """Keep a tracked-source mirror in Git state for Graphify's incremental AST cache."""
    if not shutil.which("graphify"):
        return "", "unavailable"
    work = state / "graph"
    work.mkdir(exist_ok=True)
    guard = work / "building"
    # Concurrent lanes often hit the same warm index within milliseconds.
    # Wait briefly for the mirror, but never steal a long-running build.
    deadline = time.monotonic() + 1.0
    while True:
        try:
            guard.mkdir()
            break
        except FileExistsError:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return "", "busy"
            time.sleep(min(0.025, remaining))
    try:
        mirror = work / "source"
        mirror.mkdir(exist_ok=True)
        paths = (blobs if blobs is not None else
                 subprocess.check_output(["git", "ls-files", "-z", "--", *roots]).decode().split("\0"))
        index = work / "manifest.json"
        previous = json.loads(index.read_text()) if index.exists() else {}
        current = {}
        repo_root = Path.cwd().resolve()
        for name in paths:
            src = Path(name)
            if blobs is not None:
                # Packet builds use a disposable mirror of immutable Git objects.
                if (src.suffix.lower() in CODE | {".cjs", ".mjs"} and not src.is_absolute() and ".." not in src.parts
                        and not SKIP.intersection(src.parts)):
                    dest = mirror / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(blobs[name])
                    current[name] = digest(blobs[name])
                continue
            if (src.suffix.lower() not in CODE or SKIP.intersection(src.parts)
                    or not src.is_file() or src.resolve() != repo_root / src or src.stat().st_size > 1000000):
                continue
            st = src.stat()
            current[name] = [st.st_mtime_ns, st.st_ctime_ns, st.st_size]
            dest = mirror / name
            if previous.get(name) != current[name] or not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
        for old in previous.keys() - current.keys():
            target = mirror / old
            if target.resolve().is_relative_to(mirror.resolve()):
                target.unlink(missing_ok=True)
        graph = mirror / "graphify-out/graph.json"
        if not current:
            index.write_text("{}")
            graph.unlink(missing_ok=True)
            return "", "empty"
        if current != previous or not graph.exists():
            graph.unlink(missing_ok=True)
            subprocess.run(["graphify", "update", ".", "--no-cluster", "--force"], cwd=mirror,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=90)
            index.write_text(json.dumps(current))
        data = json.loads(graph.read_text(encoding="utf8"))
        nodes = {node["id"]: node for node in data["nodes"]}
        wanted = {Path(f).as_posix().removeprefix("./") for f in files}
        def norm_source(n):
            raw = str(n.get("source_file") or "").replace("\\", "/")
            return raw.removeprefix("./")
        def label(n):
            return f"{norm_source(n)}:{n.get('source_location')} {n.get('label')}"
        lines = []
        for edge in data["links"]:
            left, right = nodes.get(edge["source"], {}), nodes.get(edge["target"], {})
            if norm_source(left) in wanted or norm_source(right) in wanted:
                lines.append(f"{label(left)} {edge.get('relation')} {label(right)}")
                if len(lines) == 18:
                    break
        return "\n".join(lines)[:1800], "indexed"
    finally:
        guard.rmdir()


def prepare(state, body, files, roots, use_graph, mode="local"):
    if mode == "card":
        return "", {"graph": "off", "source": "card"}
    graph, status = "", "off"
    if use_graph:
        try:
            graph, status = graph_neighbors(state, files, roots)
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            status = "failed"
    if mode == "graph":
        return graph[:900], {"graph": status, "source": "graph" if graph else "card"}
    pieces = [body, graph]
    per_file = 10000 // max(1, min(len(files), 6))
    for name in files[:6]:
        p = Path(name)
        if p.is_file() and p.suffix.lower() in CODE:
            with p.open("rb") as src:
                data, _ = excerpt(src, per_file)
            if b"\x00" not in data:
                pieces.append(name + "\n" + data.decode(errors="replace"))
    try:
        model_id = local_endpoint()[0]
    except ValueError:
        model_id = "invalid"
    metadata = {"graph": status, "model": model_id}
    try:
        hint, usage = diagnose("\n".join(pieces).encode()[:20000], TASK, max_tokens=2048)
        metadata.update(prompt_tokens=usage.get("prompt_tokens"), completion_tokens=usage.get("completion_tokens"))
        if hint.strip():
            return hint.strip()[:900], dict(metadata, source="qwen")
        metadata["fallback_reason"] = "empty response"
    except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, IndexError) as exc:
        metadata["fallback_reason"] = type(exc).__name__
    return graph[:900] or "Use the original card and acceptance checks.", dict(metadata, source="fallback")


def compress(log, filter_name):
    """Filter an already completed command. Its real exit status is independent."""
    if filter_name and shutil.which("rtk"):
        try:
            with open(log, "rb") as src:
                result = subprocess.run(["rtk", "pipe", "-f", filter_name], stdin=src, capture_output=True,
                                        timeout=10, check=True)
            if result.stdout.strip() and len(result.stdout) < os.path.getsize(log):
                return result.stdout.decode(errors="replace")[:2000]
        except (OSError, subprocess.SubprocessError):
            pass
    return ""
