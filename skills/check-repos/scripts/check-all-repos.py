#!/usr/bin/env python3
"""Read-only configurable fleet status reporter driven by repos.json."""

from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import re
import subprocess
import time
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).resolve().with_name("repos.json")
_UID = str(os.getuid()) if hasattr(os, "getuid") else "*"
CURSOR_LOGS_GLOB = f"/tmp/cursor-agent-logs-{_UID}/session-*.log"
OMP_LOGS_GLOB = os.path.expanduser("~/.omp/agent/sessions/*/*.jsonl")
ADB_BIN = shutil.which("adb") or os.path.expanduser("~/Android/Sdk/platform-tools/adb")


def load_repos(config_path: Path, include_disabled: bool = False) -> tuple[list[dict], list[str]]:
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"{config_path} must contain a JSON array")
    enabled: list[dict] = []
    disabled: list[str] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or Path(str(entry.get("path", ""))).name)
        is_on = bool(entry.get("enabled", True))
        if include_disabled or is_on:
            enabled.append({
                "name": name,
                "path": Path(str(entry["path"])),
                "session": str(entry.get("session") or ""),
                "enabled": is_on,
            })
        else:
            disabled.append(name)
    return enabled, disabled


def run(cmd: list[str], cwd: Path | None = None, timeout: int = 4) -> str:
    try:
        res = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return (res.stdout or res.stderr).strip()
    except Exception as exc:
        return f"<err: {exc}>"


def tail_lines(path: Path, max_bytes: int = 65536) -> list[str]:
    try:
        sz = path.stat().st_size
        with path.open("rb") as fh:
            fh.seek(max(0, sz - max_bytes))
            raw = fh.read().decode("utf-8", errors="replace")
        lines = raw.splitlines()
        return lines[1:] if sz > max_bytes and len(lines) > 1 else lines
    except Exception:
        return []


def count_md(directory: Path) -> int:
    if not directory.is_dir():
        return 0
    return sum(1 for p in directory.iterdir() if p.suffix == ".md")


def count_board_cards(inbox: Path) -> tuple[int, int, int, int]:
    open_cnt = count_md(inbox / "tasks")
    done_cnt = count_md(inbox / "done") or count_md(inbox / "tasks" / "done")
    arch_cnt = count_md(inbox / "tasks" / "archive") or count_md(inbox / "archive")
    pend_cnt = count_md(inbox / "events" / "pending")
    return open_cnt, done_cnt, arch_cnt, pend_cnt


def parse_card_meta(path: Path) -> dict[str, str]:
    lines = path.read_text(errors="replace").splitlines()
    title = lines[0].lstrip("# ").strip() if lines else path.stem
    status = owner = pri = ""
    for line in lines[:25]:
        if line.startswith("- Status:") or line.startswith("Status:"):
            status = line.split(":", 1)[1].strip()
        elif line.startswith("- Owner:") or line.startswith("Owner:"):
            owner = line.split(":", 1)[1].strip()
        elif line.startswith("- Priority:") or line.startswith("Priority:"):
            pri = line.split(":", 1)[1].strip()
    card_id = path.stem.split("-", 2)
    cid = f"{card_id[0]}-{card_id[1]}" if len(card_id) >= 2 and card_id[1].isdigit() else path.stem
    return {"id": cid, "stem": path.stem, "status": status or "unknown", "owner": owner or "unassigned", "pri": pri, "title": title}


def active_cards(tasks_dir: Path, include_all: bool = False) -> list[dict[str, str]]:
    if not tasks_dir.is_dir():
        return []
    out: list[dict[str, str]] = []
    for p in sorted(tasks_dir.glob("*.md")):
        meta = parse_card_meta(p)
        st = meta["status"]
        if include_all or (st and not st.startswith(("todo", "deferred", "queued", "unknown"))):
            out.append(meta)
    return out


def recent_board_activity(repo: Path, since_hours: int) -> dict[str, object]:
    since_arg = f"{since_hours} hours ago"
    commits_raw = run(["git", "log", f"--since={since_arg}", "--oneline"], cwd=repo, timeout=8)
    commits = [ln for ln in commits_raw.splitlines() if ln.strip() and not ln.startswith("<err:")]
    changes_raw = run(
        ["git", "log", f"--since={since_arg}", "--name-status", "--oneline", "--", ".agent-inbox/tasks/"],
        cwd=repo,
        timeout=8,
    )
    closed: list[str] = []
    added: list[str] = []
    touched: list[str] = []
    seen_c, seen_a, seen_t = set(), set(), set()
    for line in changes_raw.splitlines():
        if "\t" not in line:
            continue
        code, path_str = line.split("\t", 1)
        fname = Path(path_str).name
        if not fname.endswith(".md"):
            continue
        if code.startswith("D") and fname not in seen_c:
            seen_c.add(fname)
            closed.append(fname)
        elif code.startswith("A") and fname not in seen_a:
            seen_a.add(fname)
            added.append(fname)
        elif code.startswith("M") and fname not in seen_t:
            seen_t.add(fname)
            touched.append(fname)
    return {"commits": commits, "closed_cards": closed, "added_cards": added, "modified_cards": touched}


def inspect_ci_runs(repo: Path, limit: int = 8) -> list[dict]:
    raw = run(
        ["gh", "run", "list", "--limit", str(limit), "--json", "databaseId,displayTitle,headBranch,headSha,status,conclusion,createdAt,workflowName"],
        cwd=repo,
        timeout=10,
    )
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def list_worktrees(repo: Path) -> list[tuple[str, str, int, list[str]]]:
    raw = run(["git", "worktree", "list", "--porcelain"], cwd=repo)
    entries: list[tuple[Path, str]] = []
    cur_path: Path | None = None
    cur_branch = ""
    for line in raw.splitlines():
        if line.startswith("worktree "):
            if cur_path is not None:
                entries.append((cur_path, cur_branch))
            cur_path = Path(line.split(" ", 1)[1].strip())
            cur_branch = ""
        elif line.startswith("branch "):
            cur_branch = line.split("refs/heads/", 1)[-1].strip()
    if cur_path is not None:
        entries.append((cur_path, cur_branch))

    out: list[tuple[str, str, int, list[str]]] = []
    for wt_path, branch in entries:
        if wt_path == repo or not wt_path.is_dir():
            continue
        if not branch:
            continue
        dirty = len([ln for ln in run(["git", "status", "-s"], cwd=wt_path).splitlines() if ln.strip()])
        commits = [
            ln.strip()
            for ln in run(["git", "log", "-n", "2", "--format=%h %ai %s"], cwd=wt_path).splitlines()
            if ln.strip()
        ]
        out.append((wt_path.name, branch, dirty, commits))
        if len(out) >= 8:
            break
    return out


def _extract_codex_msgs(lines: list[str]) -> list[tuple[str, str]]:
    msgs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for ln in lines:
        try:
            o = json.loads(ln)
        except Exception:
            continue
        t = o.get("type")
        pl = o.get("payload", {})
        ts = o.get("timestamp", "")
        txt = ""
        if t == "response_item" and pl.get("type") == "message" and pl.get("role") == "assistant":
            parts = [c.get("text", "") for c in pl.get("content", []) if isinstance(c, dict) and "text" in c]
            txt = "\n".join(parts).strip()
        elif t == "event_msg" and pl.get("type") == "agent_message":
            txt = (pl.get("message") or "").strip()
        if txt and not txt.startswith("{"):
            norm = re.sub(r"\s+", " ", txt)[:600]
            key = (ts[:19], norm)
            if key not in seen:
                seen.add(key)
                msgs.append((ts, norm))
    return msgs


def _tail_codex_messages(path: Path, count: int = 5, max_scan_bytes: int = 8 * 1024 * 1024) -> list[tuple[str, str]]:
    """Scan backwards in bounded chunks until `count` recent assistant messages are found."""
    for window in (262144, 1048576, 4194304, max_scan_bytes):
        msgs = _extract_codex_msgs(tail_lines(path, window))
        if len(msgs) >= count or window >= max_scan_bytes:
            return msgs[-count:]
    return []


def latest_rollouts(repos: list[dict], msg_count: int = 5) -> dict[str, tuple[str, str, list[tuple[str, str]]]]:
    files = sorted(
        glob.glob(os.path.expanduser("~/.codex/sessions/*/*/*/*.jsonl")),
        key=os.path.getmtime,
        reverse=True,
    )
    by_cwd: dict[str, tuple[str, str, list[tuple[str, str]]]] = {}
    target_cwds = {str(r["path"]) for r in repos}
    for f in files[:80]:
        if "auto_review" in f:
            continue
        cwd = ""
        parent = None
        p = Path(f)
        try:
            with p.open(errors="replace") as fh:
                for ln in (fh.readline() for _ in range(8)):
                    if not ln:
                        continue
                    o = json.loads(ln)
                    if o.get("type") == "session_meta":
                        pl = o.get("payload", {})
                        cwd = pl.get("cwd", "")
                        parent = pl.get("parent_thread_id")
                        break
        except Exception:
            continue
        if cwd not in target_cwds or parent is not None or cwd in by_cwd:
            continue

        msgs = _tail_codex_messages(p, count=msg_count)
        mtime = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(p.stat().st_mtime))
        by_cwd[cwd] = (p.name, mtime, msgs)
        if len(by_cwd) == len(target_cwds):
            break
    return by_cwd


def inspect_herdr_panes(session: str, pane_lines: int = 8, pane_filter: str = "") -> list[str]:
    if not session:
        return ["no herdr session configured"]
    raw = run(["herdr", "--session", session, "pane", "list"])
    try:
        panes = json.loads(raw).get("result", {}).get("panes", [])
    except Exception:
        return [f"unavailable ({raw[:100]})"]
    want = pane_filter.strip().lower()
    lines: list[str] = []
    for p in panes:
        pid = p.get("pane_id") or "?"
        label = p.get("label") or "?"
        agent = p.get("agent") or p.get("agent_status") or "?"
        if want and label.lower() != want and pid.lower() != want and agent.lower() != want:
            continue
        status = p.get("agent_status") or "?"
        title = (p.get("terminal_title_stripped") or p.get("terminal_title") or "")[:55]
        scroll = p.get("scroll", {}).get("max_offset_from_bottom", 0)
        lines.append(f"{label} [{pid}] ({agent}): {status} | scrollback={scroll} | {title}")
        if pane_lines > 0 and label != "shell" and pid != "?":
            tail = run(["herdr", "--session", session, "pane", "read", pid, "--lines", str(pane_lines)], timeout=4)
            for tl in [ln.rstrip() for ln in tail.splitlines() if ln.strip()][-pane_lines:]:
                lines.append(f"      {tl[:180]}")
    return lines


def inspect_cursor_logs(enabled_paths: list[Path], recent_minutes: int = 30) -> list[str]:
    cutoff = time.time() - recent_minutes * 60
    logs = sorted(glob.glob(CURSOR_LOGS_GLOB), key=os.path.getmtime, reverse=True)
    path_strs = [str(p) for p in enabled_paths]
    out: list[str] = []
    for fp in logs:
        p = Path(fp)
        try:
            st = p.stat()
            if st.st_mtime < cutoff or st.st_size < 4096:
                continue
        except Exception:
            continue
        tail = tail_lines(p, 65536)
        ink_clears = sum(1 for ln in tail if "ink full-screen clear" in ln)
        cmds: list[str] = []
        non_ink: list[str] = []
        wd = ""
        for ln in tail:
            if "ink full-screen clear" not in ln and ln.strip():
                non_ink.append(re.sub(r"\s+", " ", ln).strip()[:190])
            if '"Executing shell command"' not in ln:
                continue
            try:
                ts = ln.split("]", 1)[0].lstrip("[")
                payload = json.loads(ln.split("logger ", 1)[1])
                meta = payload.get("metadata", {})
                wd = meta.get("workingDirectory", "") or wd
                cmd = re.sub(r"\s+", " ", meta.get("command", "")).strip()[:180]
                cmds.append(f"[{ts}] {cmd}")
            except Exception:
                continue
        if wd and path_strs and not any(wd == ps or wd.startswith(ps + "/") for ps in path_strs):
            continue
        mtime = time.strftime("%H:%M:%S", time.localtime(st.st_mtime))
        out.append(f"- {p.name} (mtime {mtime}, wd={wd or '?'}, recent_ink_clears={ink_clears})")
        for c in cmds[-2:]:
            out.append(f"    cmd: {c}")
        for ni in non_ink[-3:]:
            out.append(f"    log: {ni}")
    return out


def inspect_omp_logs(enabled_repos: list[dict], recent_minutes: int = 60) -> list[str]:
    cutoff = time.time() - recent_minutes * 60
    logs = sorted(glob.glob(OMP_LOGS_GLOB), key=os.path.getmtime, reverse=True)
    repo_tokens = [r["name"] for r in enabled_repos]
    out: list[str] = []
    for fp in logs[:16]:
        p = Path(fp)
        proj = p.parent.name
        if repo_tokens and not any(tok in proj for tok in repo_tokens):
            continue
        try:
            st = p.stat()
            if st.st_mtime < cutoff:
                continue
        except Exception:
            continue
        tail = tail_lines(p, 65536)
        events: list[str] = []
        for ln in tail:
            try:
                o = json.loads(ln)
            except Exception:
                continue
            t = o.get("type", "")
            ts = o.get("timestamp", "")
            msg = o.get("message") or {}
            role = msg.get("role", "") if isinstance(msg, dict) else ""
            if role == "assistant":
                content = msg.get("content", [])
                texts: list[str] = []
                tools: list[str] = []
                if isinstance(content, list):
                    for part in content:
                        if not isinstance(part, dict):
                            continue
                        if part.get("type") == "text" and part.get("text"):
                            texts.append(re.sub(r"\s+", " ", part["text"]).strip()[:180])
                        elif part.get("type") == "toolCall":
                            name = part.get("name", "?")
                            args = json.dumps(part.get("arguments", {}))[:160]
                            tools.append(f"{name}({args})")
                if texts:
                    events.append(f"[{ts}] assistant: {texts[-1]}")
                if tools:
                    events.append(f"[{ts}] assistant tool: {'; '.join(tools)}")
            elif role == "toolResult":
                tname = msg.get("toolName", "?")
                is_err = msg.get("isError", False)
                out_txt = ""
                c_list = msg.get("content", [])
                if isinstance(c_list, list):
                    raw_t = " ".join(c.get("text", "") for c in c_list if isinstance(c, dict)).strip()
                    if raw_t:
                        out_txt = " -> " + re.sub(r"\s+", " ", raw_t)[:180]
                events.append(f"[{ts}] toolResult({tname}, err={is_err}){out_txt}")
            elif t and t != "message":
                if t == "model_usage":
                    continue
                if t == "custom":
                    ct = o.get("customType", "")
                    if ct in ("tool_execution_start", "tool_execution_end", "message_start", "message_end", "turn_start", "turn_end", "date-cwd-reminder"):
                        continue
                    data = o.get("data")
                    txt = f"{ct}: {str(data)[:140]}" if data else ct
                    events.append(f"[{ts}] {t} {txt}")
                else:
                    events.append(f"[{ts}] {t}")
        mtime = time.strftime("%H:%M:%S", time.localtime(st.st_mtime))
        out.append(f"- {proj}/{p.name} (mtime {mtime})")
        for ev in events[-6:]:
            out.append(f"    {ev}")
    return out


def summarize_pending_events(pend_dir: Path) -> str:
    if not pend_dir.is_dir():
        return ""
    by_to: dict[str, int] = {}
    newest: list[tuple[float, str, str, str]] = []
    for p in pend_dir.glob("evt-*.md"):
        try:
            st = p.stat()
            txt = p.read_text(errors="replace")
        except Exception:
            continue
        to = kind = card = msg = ""
        for ln in txt.splitlines()[:10]:
            if ln.startswith("- To:"):
                to = ln.split(":", 1)[1].strip()
            elif ln.startswith("- Kind:"):
                kind = ln.split(":", 1)[1].strip()
            elif ln.startswith("- Card:"):
                card = ln.split(":", 1)[1].strip()
            elif ln.startswith("- Message:"):
                msg = ln.split(":", 1)[1].strip()[:140]
        by_to[to or "?"] = by_to.get(to or "?", 0) + 1
        newest.append((st.st_mtime, p.name, f"{to}/{kind}/{card}", msg))
    newest.sort(reverse=True)
    counts = ", ".join(f"{k}={v}" for k, v in sorted(by_to.items(), key=lambda kv: -kv[1]))
    lines = [f"Pending by recipient: {counts}"]
    for _, fname, meta, msg in newest[:6]:
        lines.append(f"  latest: {fname} [{meta}] {msg}")
    return "\n".join(lines)


def _proc_elapsed_and_logs(pid_dir: Path) -> tuple[str, list[str]]:
    elapsed = "?"
    log_tails: list[str] = []
    try:
        uptime_s = float(Path("/proc/uptime").read_text().split()[0])
        stat_rest = (pid_dir / "stat").read_text().rsplit(")", 1)[1].split()
        starttime_ticks = int(stat_rest[19])
        clk = os.sysconf("SC_CLK_TCK")
        secs = max(0, int(uptime_s - (starttime_ticks / clk)))
        mins, rem = divmod(secs, 60)
        elapsed = f"{mins}m{rem:02d}s"
    except Exception:
        pass
    seen_paths: set[str] = set()
    for fd in ("1", "2"):
        try:
            target = os.readlink(pid_dir / "fd" / fd)
        except Exception:
            continue
        if target.startswith("/") and "(deleted)" not in target and target not in seen_paths:
            p = Path(target)
            if p.is_file():
                seen_paths.add(target)
                tail = [ln.strip() for ln in tail_lines(p, 16384) if ln.strip()]
                log_tails.append(f"fd{fd}={target} (last 5 lines):")
                for ln in tail[-5:]:
                    log_tails.append(f"      {ln[:200]}")
    return elapsed, log_tails


def _walk_recent_files(root: Path, cutoff: float, max_depth: int = 5) -> list[tuple[float, Path, int]]:
    """Bounded recursive scan for recent logs, journals, and E2E result artifacts."""
    skip_dirs = {"__pycache__", "node_modules", ".git", "preflight", "reboot", "receiver"}
    matches: list[tuple[float, Path, int]] = []
    if not root.is_dir():
        return matches
    root_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        cur = Path(dirpath)
        depth = len(cur.parts) - root_depth
        dirnames[:] = [
            d for d in dirnames
            if d not in skip_dirs and "profile" not in d and depth < max_depth
        ]
        for fname in filenames:
            is_log = fname.endswith(".log") or fname == "journal.jsonl" or fname == "verdict.txt"
            is_json = fname in ("result.json",) or fname.endswith(("-use.json", "-launch.json", "-audit.json", "-exit.json"))
            if not (is_log or is_json):
                continue
            fpath = cur / fname
            try:
                st = fpath.stat()
            except Exception:
                continue
            if st.st_mtime >= cutoff:
                matches.append((st.st_mtime, fpath, st.st_size))
    matches.sort(reverse=True)
    return matches


def _format_journal_tail(path: Path, count: int = 6) -> list[str]:
    out: list[str] = []
    for ln in tail_lines(path, 16384)[-count:]:
        try:
            o = json.loads(ln)
        except Exception:
            continue
        utc = str(o.get("utc", ""))[11:19]
        step = str(o.get("step", "?"))
        role = f" ({o['role']})" if o.get("role") else ""
        msg = f": {str(o['message'])[:140]}" if o.get("message") else ""
        out.append(f"      [{utc}Z] {step}{role}{msg}")
    return out


def _format_json_summary(path: Path) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return ""
    if not isinstance(data, dict):
        return ""
    keys = ("ok", "operation", "status", "span_count", "goodput_mbps", "mbps", "elapsed_ms", "closed", "sources")
    parts: list[str] = []
    for k in keys:
        if k in data:
            val = data[k]
            if k == "sources" and isinstance(val, dict):
                val = {s.split("/")[0]: n for s, n in val.items()}
            parts.append(f"{k}={val}")
    proof = data.get("proof")
    if isinstance(proof, dict):
        for k in ("ok", "useful_result", "client_exit", "elapsed_ms"):
            if k in proof:
                parts.append(f"proof.{k}={proof[k]}")
    return ", ".join(parts)[:180]


def inspect_recent_assignments(inbox_dir: Path, recent_minutes: int = 90, limit: int = 10) -> list[str]:
    """Summarize recently updated nested assignment/gate logs, journals, and E2E receipts."""
    assign_dir = inbox_dir / "assignments"
    cutoff = time.time() - recent_minutes * 60
    files = _walk_recent_files(assign_dir, cutoff)
    out: list[str] = []
    for mtime, fpath, size in files[:limit]:
        rel = fpath.relative_to(assign_dir)
        ts = time.strftime("%H:%M:%S", time.localtime(mtime))
        size_kb = max(1, (size + 1023) // 1024)
        out.append(f"  - {rel} ({size_kb}K, mtime {ts})")
        if fpath.name == "journal.jsonl":
            out.extend(_format_journal_tail(fpath))
        elif fpath.suffix == ".json":
            summary = _format_json_summary(fpath)
            if summary:
                out.append(f"      {summary}")
        else:
            lines = [ln.strip() for ln in tail_lines(fpath, 8192) if ln.strip()]
            for ln in lines[-4:]:
                out.append(f"      {ln[:180]}")
    return out


def inspect_recent_validation_docs(repo: Path, recent_hours: int = 24, limit: int = 5) -> list[str]:
    """List recently updated E2E/validation markdown reports under docs/validation."""
    val_dir = repo / "docs" / "validation"
    if not val_dir.is_dir():
        return []
    cutoff = time.time() - recent_hours * 3600
    docs: list[tuple[float, Path]] = []
    for p in val_dir.rglob("*.md"):
        try:
            st = p.stat()
            if st.st_mtime >= cutoff:
                docs.append((st.st_mtime, p))
        except Exception:
            continue
    docs.sort(reverse=True)
    out: list[str] = []
    for mtime, p in docs[:limit]:
        rel = p.relative_to(repo)
        ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime))
        lines = [ln.strip() for ln in p.read_text(errors="replace").splitlines() if ln.strip()]
        title = lines[0].lstrip("# ").strip() if lines else p.stem
        lead = next((ln for ln in lines[1:6] if not ln.startswith("#")), "")
        out.append(f"  - {rel} ({ts}) — {title}")
        if lead:
            out.append(f"      {lead[:180]}")
    return out


def inspect_running_tests(enabled_paths: list[Path]) -> list[str]:
    if not Path("/proc").is_dir():
        return []
    out: list[str] = []
    tokens = [p.name for p in enabled_paths]
    test_keys = (
        "go test", " -race", "gradlew", "pytest", "verify-", "verify.sh",
        "test.exe", "xcodebuild", "regression", "overnight-", "smoke", "qualify",
    )
    skip_cmds = ("playwright-mcp", "check-all-repos.py", "watch-inbox", "codex-linux-sandbox", "bwrap ")
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmd = (entry / "cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()
            cwd = os.readlink(entry / "cwd") if (entry / "cwd").exists() else ""
        except Exception:
            continue
        if not cmd or any(sk in cmd for sk in skip_cmds):
            continue
        if any(k in cmd for k in test_keys):
            if tokens and cwd and not any(t in cwd or t in cmd for t in tokens):
                continue
            elapsed, log_tails = _proc_elapsed_and_logs(entry)
            out.append(f"- pid {entry.name} (elapsed {elapsed}, cwd={cwd}): {cmd[:200]}")
            for lt in log_tails:
                out.append(f"    {lt}")
    return out[:40]


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Read-only fleet status reporter using repos.json")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Path to repos.json array")
    ap.add_argument("--all", action="store_true", help="Include disabled entries too")
    ap.add_argument("--repo", default="", help="Filter to a single repo name (case-insensitive)")
    ap.add_argument("--pane", default="", help="Filter herdr panes to a single label/pane_id/agent (case-insensitive)")
    ap.add_argument("--pane-lines", type=int, default=8, help="Recent lines to read from each non-shell herdr pane (0 disables)")
    ap.add_argument("--codex-msgs", type=int, default=5, help="Recent assistant messages to read from the latest Codex rollout (default: 5)")
    ap.add_argument("--e2e-minutes", type=int, default=90, help="Window in minutes for recent nested assignment/E2E logs and receipts (default: 90)")
    ap.add_argument("--since-hours", type=int, default=0, help="Include commits and closed/added/modified cards over the last N hours")
    ap.add_argument("--cards", action="store_true", help="List all open cards (not just active/review/blocked) with status counts")
    ap.add_argument("--ci", type=int, nargs="?", const=8, default=0, metavar="N", help="Query last N GitHub Actions runs per repo via gh")
    ap.add_argument("--json", action="store_true", help="Output structured JSON report for automation/artifacts")
    return ap.parse_args()


def main() -> None:
    args = parse_args()
    repos, disabled = load_repos(args.config, include_disabled=args.all)
    if args.repo:
        want_repo = args.repo.strip().lower()
        repos = [r for r in repos if r["name"].lower() == want_repo]
    report: dict[str, object] = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
        "config": str(args.config),
        "disabled": disabled,
        "repos": [],
    }
    if not args.json:
        print(f"=== FLEET STATUS ({report['generated_at']}) ===")
        print(f"Config: {args.config} | enabled={[r['name'] for r in repos]} | disabled={disabled}")

    rollouts = latest_rollouts(repos, msg_count=max(1, args.codex_msgs))
    for entry in repos:
        name = entry["name"]
        repo: Path = entry["path"]
        session = entry["session"]
        repo_data: dict[str, object] = {"name": name, "path": str(repo), "session": session}
        if not repo.is_dir():
            if not args.json:
                print(f"\n================ {name} ({session or 'no-session'}) ================")
                print(f"Repo path missing: {repo}")
            repo_data["missing"] = True
            report["repos"].append(repo_data)
            continue

        inbox = repo / ".agent-inbox"
        open_cnt, done_cnt, arch_cnt, pend_cnt = count_board_cards(inbox)
        branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo)
        head_sha = run(["git", "rev-parse", "--short=9", "HEAD"], cwd=repo)
        dirty = len([ln for ln in run(["git", "status", "-s"], cwd=repo).splitlines() if ln.strip()])
        repo_data.update({
            "branch": branch,
            "head_sha": head_sha,
            "dirty": dirty,
            "board": {"open": open_cnt, "done": done_cnt, "archive": arch_cnt, "pending_events": pend_cnt},
        })

        all_open = active_cards(inbox / "tasks", include_all=True)
        act = [c for c in all_open if not c["status"].startswith(("todo", "deferred", "queued", "unknown"))]
        recent_commits = run(["git", "log", "-n", "4", "--format=  %h %ai: %s"], cwd=repo).splitlines()
        since_data = recent_board_activity(repo, args.since_hours) if args.since_hours > 0 else None
        ci_runs = inspect_ci_runs(repo, limit=args.ci) if args.ci > 0 else None
        recent_logs = inspect_recent_assignments(inbox, recent_minutes=max(1, args.e2e_minutes))
        val_docs = inspect_recent_validation_docs(repo)
        wts = list_worktrees(repo)
        panes = inspect_herdr_panes(session, pane_lines=args.pane_lines, pane_filter=args.pane)
        ro = rollouts.get(str(repo))

        repo_data["cards"] = all_open if args.cards else act
        repo_data["recent_commits"] = recent_commits
        if since_data is not None:
            repo_data["since"] = since_data
        if ci_runs is not None:
            repo_data["ci_runs"] = ci_runs
        repo_data["recent_assignments"] = recent_logs
        repo_data["recent_validation_docs"] = val_docs
        repo_data["worktrees"] = [{"name": n, "branch": b, "dirty": d, "commits": c} for n, b, d, c in wts]
        repo_data["herdr_panes"] = panes
        if ro:
            repo_data["codex_session"] = {"file": ro[0], "mtime": ro[1], "messages": [{"ts": ts, "text": txt} for ts, txt in ro[2]]}
        report["repos"].append(repo_data)

        if args.json:
            continue

        print(f"\n================ {name} ({session or 'no-session'}) ================")
        print(f"Branch: {branch}@{head_sha} | dirty={dirty} | Board: open={open_cnt} done={done_cnt} archive={arch_cnt} pending_events={pend_cnt}")
        if pend_cnt:
            ps = summarize_pending_events(inbox / "events" / "pending")
            if ps:
                print(ps)

        print("Recent commits:")
        for ln in recent_commits:
            print(ln)

        if since_data is not None:
            commits = since_data["commits"]
            print(f"Activity in last {args.since_hours}h: {len(commits)} commits | closed={len(since_data['closed_cards'])} added={len(since_data['added_cards'])} touched={len(since_data['modified_cards'])}")
            if since_data["closed_cards"]:
                print("  Closed cards:", ", ".join(Path(f).stem.split("-")[0] + "-" + Path(f).stem.split("-")[1] if "-" in f else f for f in since_data["closed_cards"]))
            if since_data["added_cards"]:
                print("  Added cards:", ", ".join(Path(f).stem.split("-")[0] + "-" + Path(f).stem.split("-")[1] if "-" in f else f for f in since_data["added_cards"]))
            for ln in commits[:20]:
                print(f"  * {ln}")
            if len(commits) > 20:
                print(f"  ... (+{len(commits) - 20} more commits)")

        if ci_runs is not None and ci_runs:
            print(f"Recent GitHub Actions runs (last {len(ci_runs)}):")
            for r in ci_runs:
                sha = str(r.get("headSha", ""))[:9]
                print(f"  - [{r.get('conclusion') or r.get('status')}] {r.get('workflowName')} @ {sha} ({r.get('headBranch')}): {r.get('displayTitle')}")

        if args.cards:
            print(f"All open cards ({len(all_open)}):")
            for c in all_open:
                print(f"  - {c['id']}: {c['status']} ({c['owner']}) — {c['title']}")
        elif act:
            print(f"Active/review/blocked open cards ({len(act)}):")
            for c in act:
                print(f"  - {c['id']}: {c['status']} ({c['owner']}) — {c['title']}")

        if recent_logs:
            print(f"Recent E2E/assignment logs & receipts (<{args.e2e_minutes}m):")
            for ln in recent_logs:
                print(ln)

        if val_docs:
            print("Recent validation docs (<24h):")
            for ln in val_docs:
                print(ln)

        if wts:
            print("Worker worktrees:")
            for wt_name, wt_branch, wt_dirty, wt_commits in wts:
                print(f"  - {wt_name} [{wt_branch}] (dirty={wt_dirty})")
                for c in wt_commits:
                    print(f"      {c}")

        print("Herdr panes:")
        for pane_line in panes:
            print(f"  - {pane_line}")

        if ro:
            fname, mtime, msgs = ro
            print(f"Latest Codex session: {fname} (mtime {mtime})")
            for ts, txt in msgs:
                print(f"  [{ts}] {txt}")

    enabled_paths = [r["path"] for r in repos]
    omp_activity = inspect_omp_logs(repos)
    cursor_activity = inspect_cursor_logs(enabled_paths)
    running = inspect_running_tests(enabled_paths)
    adb_out = run([ADB_BIN, "devices", "-l"], timeout=3) if Path(ADB_BIN).is_file() else ""

    if args.json:
        report["omp_activity"] = omp_activity
        report["cursor_activity"] = cursor_activity
        report["running_tests"] = running
        report["adb_devices"] = adb_out.splitlines() if adb_out else []
        print(json.dumps(report, indent=2))
        return

    if omp_activity:
        print("\n================ ACTIVE OMP LOGS (<60m) ================")
        for ln in omp_activity:
            print(ln)

    if cursor_activity:
        print("\n================ ACTIVE CURSOR LOGS (<30m) ================")
        for ln in cursor_activity:
            print(ln)

    if running:
        print("\n================ RUNNING TEST PROCESSES ================")
        for ln in running:
            print(ln)

    if adb_out:
        print("\n================ ADB DEVICES ================")
        print(adb_out)


if __name__ == "__main__":
    main()
