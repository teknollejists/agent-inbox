"""Single-use project policy decisions for structured lab plans. Never runs a lab command."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import time

from inbox_notify import is_suspended, load_routes

# Operation definitions are closed. An operator can narrow the targets or
# disable an operation but cannot promote arbitrary text into a trusted action.
OPERATIONS = {
    "health-check": ("routine", "Read-only health, readiness or parity checks without sensitive output"),
    "smoke-retry": ("routine", "One affected smoke leg after repair, within the original retry budget"),
    "rebuild": ("routine", "Rebuild a candidate artifact without replacing running services"),
    "restart": ("routine", "Restart one existing stateless lab service in place, preserving volumes and configuration"),
    "harness-reset": ("routine", "Reset only disposable harness processes for this test run"),
    "clear-build-cache": ("low", "Clear only verified disposable build cache, preserving active and rollback artifacts"),
    "create-partition": ("low", "Supported partition-only creation of a new empty future partition, no row movement"),
    "add-index": ("low", "Add one non-unique index online with bounded lock time and no table rewrite"),
    "redeploy": ("moderate", "State-preserving rollout with exact artifacts, preflight and verified rollback"),
    "additive-schema": ("moderate", "Supported additive-only schema change, no rewrite, backfill, compaction or data mutation"),
}
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
SHA = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
CHECKS = ("lab_only", "within_assignment", "retry_budget", "no_protected_changes",
          "no_other_effects", "no_denial_or_pending_approval")
WINDOW = 1200
TTL = 180


def state(repo):
    return repo / ".git/inbox-run/lab"


def policy_path(repo):
    key = hashlib.sha256(str(repo.resolve()).encode()).hexdigest()[:24]
    return Path.home() / ".config/agent-inbox/labs" / (key + ".json")


def read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 32768:
        raise ValueError("Missing or invalid policy/request")
    return json.loads(path.read_text(encoding="utf8"))


def write(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf8") as f:
        json.dump(data, f, sort_keys=True)
    os.replace(f.name, path)


def policy(repo):
    cfg = read(policy_path(repo))
    if (cfg.get("repo") != str(repo) or cfg.get("version") != 1 or
            not TOKEN.fullmatch(cfg["lane"]) or not isinstance(cfg["targets"], dict) or
            not cfg["targets"] or not all(TOKEN.fullmatch(t) and isinstance(ops, list)
                                          and ops and set(ops) <= OPERATIONS.keys()
                                          for t,ops in cfg["targets"].items())):
        raise ValueError("Invalid lab policy")
    return cfg


def enabled(repo):
    return policy_path(repo).is_file()


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def revision(repo, name):
    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "--verify", name+"^{commit}"],
                                   text=True, timeout=5, stderr=subprocess.DEVNULL).strip()


def classify(plan, cfg):
    if not isinstance(plan, dict) or set(plan) != {"operation","target","candidate","resource","checks","rollback","intent_sha256"}:
        raise ValueError("Expected the exact plan fields from agent-inbox-lab status")
    op, target = plan["operation"], plan["target"]
    if op not in OPERATIONS or op not in cfg["targets"].get(target, []):
        raise ValueError("Operation or target outside delegation")
    if not re.fullmatch("[a-f0-9]{64}", plan["intent_sha256"]):
        raise ValueError("Bind decision to a SHA-256 digest of the exact proposed action")
    if not TOKEN.fullmatch(plan["resource"]) or not SHA.fullmatch(plan["candidate"]):
        raise ValueError("Use one resource ID and the exact candidate commit")
    if re.search(r"(?i)(?:^|[_.-])(prod(?:uction)?|tenant|certs?|pki|identity|keys?|secrets?|"
                 r"credential|issuer|auth|vault|backup|migrator|root|admin|policy)(?:$|[_.-])", plan["resource"]):
        raise ValueError("Protected resource requires operator review")
    tier, _ = OPERATIONS[op]
    expected = set(CHECKS)
    if tier != "routine":
        expected.update(("bounded", "preflight_passed", "reversible"))
    if tier == "moderate":
        expected.update(("backup_verified", "rollback_verified"))
    checks = plan["checks"]
    if not isinstance(checks, dict) or set(checks) != expected or not all(v is True for v in checks.values()):
        raise ValueError("Missing or failed preflight, protected change or approval boundary")
    if plan["rollback"] != ("none" if tier=="routine" else "verified"):
        raise ValueError("Rollback evidence required")
    return tier


def guard(repo, cfg, plan, watch):
    from inbox_watchdog import config
    lane = cfg["lane"]
    inbox = repo / ".agent-inbox"
    if (not watch or watch != config(repo) or watch["authority"]=="observe" or lane not in watch["targets"]
            or is_suspended(inbox, lane) or is_suspended(inbox,"watchdog")
            or load_routes(inbox).get(lane,lane) != lane or policy(repo) != cfg):
        raise ValueError("Hold or policy change")
    if revision(repo,plan["candidate"]) != plan["candidate"]:
        raise ValueError("Unknown candidate")
    return revision(repo,"HEAD")


def assess(repo, watch, plan, cfg, vote, now=time.time):
    tier = classify(plan,cfg)
    head = guard(repo,cfg,plan,watch)
    reviewers = []
    if tier != "routine":
        if watch["provider"] != "qwen":
            raise ValueError("Qwen review unavailable")
        reviewers.append("qwen")
    if tier == "moderate":
        if watch.get("frontier") not in ("agy","claude","codex"):
            raise ValueError("No frontier reviewer")
        reviewers.append(watch["frontier"])
    # No commands, paths, raw scrollback, or free-form model instructions.
    item = dict(action="lab", tier=tier, scope=OPERATIONS[plan["operation"]][1], plan=plan)
    for reviewer in reviewers:
        if vote(repo,watch,reviewer,item,"") != "allow":
            raise ValueError(reviewer+" withheld concurrence")
        if guard(repo,cfg,plan,watch) != head:
            raise ValueError("Checkout changed")
    return dict(decision="delegated", tier=tier, reviewers=reviewers, head=head,
                plan_hash=digest(plan), expires=int(now())+90)


def handle(repo, watch, vote, audit, alert):
    """Process one synchronous client request per tick, independent of pane prompts."""
    root=state(repo)
    if not root.is_dir() or not enabled(repo) or root.is_symlink() or root.parent.is_symlink():
        return
    for path in sorted(root.glob("*.request")):
        token=path.stem
        if not re.fullmatch("[a-f0-9]{32}", token):
            continue
        claimed=path.with_suffix(".processing")
        try:
            path.rename(claimed)
        except FileNotFoundError:
            continue
        lane="lead"
        record=dict(request=token, action="lab")
        try:
            job=read(claimed)
            cfg=policy(repo)
            lane=cfg["lane"]
            plan=job["plan"]
            tier=classify(plan,cfg)
            if (job["policy"] != digest(cfg) or job["lane"] != lane or job["token"] != token or
                    not 0 <= time.time()-job["created"] < TTL):
                raise ValueError("Stale or mismatched request")
            record.update(lane=lane, tier=tier, operation=plan["operation"], target=plan["target"],
                          resource=plan["resource"], candidate=plan["candidate"], plan_hash=digest(plan))
            boundary=digest([plan["target"],plan["resource"],plan["operation"]])
            ledger=root/"recent.json"
            recent=read(ledger) if ledger.exists() else []
            recent=[row for row in recent if row["time"]>time.time()-WINDOW]
            limit=1 if plan["operation"]=="smoke-retry" else 2
            if (len(recent)>=24 or sum(r["boundary"]==boundary for r in recent)>=limit
                    or any(r["boundary"]==boundary and r["result"]=="human" for r in recent)):
                raise ValueError("Review or retry limit reached")
            entry=dict(boundary=boundary,time=time.time(),result="human")
            recent.append(entry)
            write(ledger,recent)
            result=assess(repo,watch,plan,cfg,vote)
            result.update(scope=OPERATIONS[plan["operation"]][1],intent_sha256=plan["intent_sha256"],
                          request=token,uses=1)
            if time.time()-job["created"] >= TTL or not claimed.exists():
                raise ValueError("Request expired")
            entry["result"]="delegated"
            write(ledger,recent)
        except Exception as exc:
            # Invalid plans and provider failures never become grants.
            reason=str(exc) if type(exc) is ValueError else type(exc).__name__
            result=dict(decision="human",reason=reason[:150])
        audit(repo,**{**record,**result})
        if result["decision"]=="human":
            alert(repo,lane,"lab decision requires review")
        write(path.with_suffix(".response"),result)
        claimed.unlink(missing_ok=True)
        return result


def request(repo, plan, lane):
    cfg=policy(repo)
    if lane != cfg["lane"]:
        raise ValueError("Lane outside delegation")
    root=state(repo)
    if root.is_symlink() or root.parent.is_symlink():
        raise ValueError("Unexpected lab state path")
    token=secrets.token_hex(16)
    path=root/(token+".request")
    response=path.with_suffix(".response")
    started=time.time()
    write(path,dict(plan=plan,lane=lane,token=token,created=started,policy=digest(cfg)))
    try:
        while time.time()-started<TTL:
            if response.is_file():
                result=read(response)
                if result.get("decision")=="delegated":
                    from inbox_watchdog import config
                    if (result["request"]!=token or result["plan_hash"]!=digest(plan) or time.time()>=result["expires"]
                            or result["head"]!=guard(repo,cfg,plan,config(repo))):
                        raise ValueError("Decision expired or scope changed")
                return result
            time.sleep(.5)
        raise ValueError("Watchdog timeout")
    finally:
        for ext in (".request",".processing",".response"):
            path.with_suffix(ext).unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("status","request","preview","off"))
    parser.add_argument("--repo",type=Path,default=Path.cwd())
    parser.add_argument("--lane")
    parser.add_argument("--plan",type=Path)
    args=parser.parse_args()
    repo=args.repo.resolve()
    if args.action=="off":
        policy_path(repo).unlink(missing_ok=True)
        return
    if args.action=="status":
        print(json.dumps(dict(policy=policy(repo) if enabled(repo) else None, path=str(policy_path(repo)),
            operations=OPERATIONS,required=CHECKS,low_extra=["preflight_passed","bounded","reversible"],
            moderate_extra=["backup_verified","rollback_verified"],
            fields=["operation","target","resource","candidate","intent_sha256","checks","rollback"]),indent=2))
        return
    if not args.plan or not args.lane:
        parser.error("Use --lane and --plan")
    plan=read(args.plan)
    if args.action=="preview":
        cfg=policy(repo)
        if cfg["lane"]!=args.lane:
            raise ValueError("Lane outside delegation")
        print(json.dumps(dict(decision="preview",tier=classify(plan,cfg))))
        return
    result=request(repo,plan,args.lane)
    print(json.dumps(result))
    if result["decision"]!="delegated":
        raise SystemExit(2)


if __name__=="__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        print(json.dumps(dict(decision="human",reason=str(exc)[:160])))
        raise SystemExit(2)
