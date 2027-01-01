import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import inbox_lab as lab
import inbox_watchdog as watchdog
import watchdog_review


class LabTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        subprocess.run(["git","init","-q",str(self.repo)],check=True)
        subprocess.run(["git","-C",str(self.repo),"-c","user.name=Test","-c","user.email=test@example.org",
                        "-c","commit.gpgsign=false","commit","--allow-empty","-qm","test"],check=True)
        self.box = self.repo/".agent-inbox"
        self.box.mkdir()
        self.home = patch.object(Path,"home",return_value=self.repo)
        self.home.start()
        self.addCleanup(self.home.stop)
        self.cfg = dict(version=1,repo=str(self.repo),lane="cp",targets={"lab1":list(lab.OPERATIONS)})
        lab.write(lab.policy_path(self.repo),self.cfg)
        lab.write(watchdog.config_path(self.repo),dict(provider="qwen",frontier="agy",targets=["cp"],
                                                      authority="interrupt",minutes=20))
        self.watch = watchdog.config(self.repo)
        self.ask = Mock(return_value="allow")
        self.audit, self.alert = Mock(), Mock()

    def plan(self, op):
        checks = dict.fromkeys(lab.CHECKS,True)
        tier = lab.OPERATIONS[op][0]
        if tier != "routine":
            checks.update(bounded=True,preflight_passed=True,reversible=True)
        if tier == "moderate":
            checks.update(backup_verified=True,rollback_verified=True)
        return dict(operation=op,resource="example",target="lab1",checks=checks,
                    intent_sha256=hashlib.sha256(b"example").hexdigest(),
                    candidate=lab.revision(self.repo,"HEAD"),rollback="none" if tier=="routine" else "verified")

    def deliver(self, plan, **changes):
        token = os.urandom(16).hex()
        job = dict(token=token,policy=lab.digest(self.cfg),lane="cp",created=time.time(),plan=plan)
        lab.write(lab.state(self.repo)/(token+".request"),dict(job,**changes))
        return lab.handle(self.repo,self.watch,self.ask,self.audit,self.alert)

    def test_tiers(self):
        for op, expected in [("restart",[]),("create-partition",["qwen"]),("redeploy",["qwen","agy"])]:
            result = self.deliver(self.plan(op))
            self.assertEqual(result["decision"],"delegated")
            self.assertEqual(result["reviewers"],expected)
            self.assertEqual(result["uses"],1)
            self.assertLessEqual(result["expires"],time.time()+90)
        self.assertEqual(self.ask.call_count,3)
        self.assertEqual(self.audit.call_count,3)
        self.alert.assert_not_called()

    def test_protected_and_unknown(self):
        plan = self.plan("additive-schema")
        for change in (dict(target="production"), dict(resource="tenant-records"),dict(operation="full-migrator"),
                       dict(operation="delete"),dict(resource="root-cert"),dict(operation="backfill"),
                       dict(command="arbitrary"),dict(candidate="bad"),dict(intent_sha256="")):
            self.assertEqual(self.deliver(dict(plan,**change))["decision"],"human")
        for field in plan["checks"]:
            checks = dict(plan["checks"],**{field:False})
            self.assertEqual(self.deliver(dict(plan,checks=checks))["decision"],"human")
        self.assertEqual(self.deliver(plan,lane="other")["decision"],"human")
        self.assertEqual(self.deliver(plan,created=0)["decision"],"human")
        self.ask.assert_not_called()

    def test_denial_no_repeat(self):
        self.ask.side_effect=["allow","wait"]
        plan=self.plan("redeploy")
        for _ in range(2):
            self.assertEqual(self.deliver(plan)["decision"],"human")
        self.assertEqual(self.ask.call_count,2)

    def test_hold_during_review(self):
        def pause(*args):
            (self.box/"SUSPENDED-RECIPIENTS").write_text("cp")
            return "allow"
        self.ask.side_effect=pause
        self.assertEqual(self.deliver(self.plan("redeploy"))["decision"],"human")
        self.ask.assert_called_once()

    def test_network_failure_and_retry_limit(self):
        self.ask.side_effect=TimeoutError
        self.assertEqual(self.deliver(self.plan("add-index"))["decision"],"human")
        plan=self.plan("smoke-retry")
        self.assertEqual(self.deliver(plan)["decision"],"delegated")
        self.assertEqual(self.deliver(plan)["decision"],"human")

    def test_cli_consumption(self):
        def process(_):
            lab.handle(self.repo,self.watch,self.ask,self.audit,self.alert)
        with patch.object(lab.time,"sleep",side_effect=process):
            result=lab.request(self.repo,self.plan("health-check"),"cp")
        self.assertEqual(result["decision"],"delegated")
        self.assertFalse(list(lab.state(self.repo).glob("*.response")))

    def test_review_isolated(self):
        with patch.object(watchdog_review,"frontier",return_value='{"decision":"allow"}'):
            self.assertEqual(watchdog_review.review(self.repo,self.watch,"agy",{"action":"lab"},""),"allow")
            self.assertEqual(watchdog_review.review(self.repo,self.watch,"agy",{"action":"idle"},""),"wait")
