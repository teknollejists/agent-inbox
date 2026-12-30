from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "docsmith.py"
ASSETS = SKILL_ROOT / "assets"

SPEC = importlib.util.spec_from_file_location("docsmith_cli", SCRIPT)
assert SPEC and SPEC.loader
docsmith_cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(docsmith_cli)


class DocsmithCliTests(unittest.TestCase):
    def run_cli(self, *args: object) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *(str(arg) for arg in args)],
            capture_output=True,
            text=True,
            check=False,
        )

    def write_json(self, path: Path, data: dict) -> None:
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def create_valid_workspace(self, root: Path) -> None:
        result = self.run_cli("init", root)
        self.assertEqual(result.returncode, 0, result.stderr)
        shutil.copyfile(ASSETS / "project.example.json", root / ".docsmith" / "project.json")
        shutil.copyfile(ASSETS / "benchmark.example.json", root / ".docsmith" / "benchmark" / "example.json")
        shutil.copyfile(ASSETS / "audit.example.json", root / ".docsmith" / "audit" / "example.json")
        shutil.copyfile(ASSETS / "evidence.example.json", root / ".docsmith" / "evidence" / "example-feature.json")
        shutil.copyfile(ASSETS / "plan.example.json", root / ".docsmith" / "plans" / "apply-setting-guide.json")
        shutil.copyfile(ASSETS / "visual.example.json", root / ".docsmith" / "visuals" / "applied-state.json")
        shutil.copyfile(ASSETS / "assessment.example.json", root / ".docsmith" / "assessments" / "example.json")
        shutil.copyfile(ASSETS / "gap.example.json", root / ".docsmith" / "gaps" / "gap-recovery-observability.json")
        shutil.copyfile(ASSETS / "review.example.json", root / ".docsmith" / "reviews" / "apply-setting-guide.json")
        for directory in (root / "docs" / "evidence", root / "references", root / "src", root / "tests", root / "api"):
            directory.mkdir(parents=True, exist_ok=True)
        (root / "docs" / "terminology.md").touch()
        (root / "docs" / "existing-guide.md").touch()
        (root / "docs" / "evidence" / "example-state.png").touch()
        (root / "references" / "exemplary-guide.pdf").touch()
        (root / "api" / "openapi.json").write_text("{}\n", encoding="utf-8")
        (root / "tests" / "settings_test.py").touch()

    def test_init_creates_neutral_workspace_and_refuses_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            first = self.run_cli("init", root)
            self.assertEqual(first.returncode, 0, first.stderr)
            profile = root / ".docsmith" / "project.json"
            self.assertTrue(profile.is_file())
            self.assertEqual(json.loads(profile.read_text())["product"]["name"], "Example Product")
            for directory in ("benchmark", "audit", "evidence", "plans", "visuals", "assessments", "reviews", "gaps"):
                self.assertTrue((root / ".docsmith" / directory).is_dir())
            second = self.run_cli("init", root)
            self.assertNotEqual(second.returncode, 0)
            self.assertIn("will not overwrite", second.stderr)

    def test_example_records_pass_individual_and_workspace_validation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            self.create_valid_workspace(root)
            commands = (
                ("profile", root / ".docsmith" / "project.json"),
                ("benchmark", root / ".docsmith" / "benchmark" / "example.json"),
                ("audit", root / ".docsmith" / "audit" / "example.json"),
                ("evidence", root / ".docsmith" / "evidence" / "example-feature.json"),
                ("plan", root / ".docsmith" / "plans" / "apply-setting-guide.json"),
                ("visual", root / ".docsmith" / "visuals" / "applied-state.json"),
                ("assessment", root / ".docsmith" / "assessments" / "example.json"),
                ("gap", root / ".docsmith" / "gaps" / "gap-recovery-observability.json"),
                ("review", root / ".docsmith" / "reviews" / "apply-setting-guide.json"),
                ("validate", root),
            )
            for command in commands:
                with self.subTest(command=command[0]):
                    result = self.run_cli(*command)
                    self.assertEqual(result.returncode, 0, result.stderr)
            review = self.run_cli("review", root / ".docsmith" / "reviews" / "apply-setting-guide.json")
            self.assertIn("weighted score", review.stdout)

    def test_unknown_source_and_invalid_claim_state_fail(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "evidence.json"
            data = json.loads((ASSETS / "evidence.example.json").read_text())
            data["claims"][0]["source_ids"] = ["missing-source"]
            data["claims"][1]["status"] = "assumed"
            self.write_json(path, data)
            result = self.run_cli("evidence", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unknown source ID", result.stderr)
            self.assertIn("claims[1].status", result.stderr)

    def test_workflow_requires_verification_status_sources_and_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "evidence.json"
            data = json.loads((ASSETS / "evidence.example.json").read_text())
            data["workflows"][0].pop("verification")
            self.write_json(path, data)
            result = self.run_cli("evidence", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("workflows[0].verification", result.stderr)

    def test_workspace_rejects_missing_local_evidence_source(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            self.create_valid_workspace(root)
            evidence_path = root / ".docsmith" / "evidence" / "example-feature.json"
            evidence = json.loads(evidence_path.read_text())
            evidence["sources"][0]["location"] = "docs/evidence/absent.png"
            self.write_json(evidence_path, evidence)
            result = self.run_cli("validate", root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("evidence source does not exist", result.stderr)

    def test_workspace_rejects_unknown_pack_and_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            self.create_valid_workspace(root)
            plan_path = root / ".docsmith" / "plans" / "apply-setting-guide.json"
            plan = json.loads(plan_path.read_text())
            plan["evidence_packs"] = ["missing-pack"]
            plan["required_claim_ids"] = ["missing-claim"]
            self.write_json(plan_path, plan)
            result = self.run_cli("validate", root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unknown evidence pack", result.stderr)
            self.assertIn("is not in selected evidence packs", result.stderr)

    def test_workspace_rejects_unknown_benchmark_pattern(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            self.create_valid_workspace(root)
            plan_path = root / ".docsmith" / "plans" / "apply-setting-guide.json"
            plan = json.loads(plan_path.read_text())
            plan["benchmark_pattern_ids"] = ["missing-pattern"]
            self.write_json(plan_path, plan)
            result = self.run_cli("validate", root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unknown benchmark pattern ID", result.stderr)

    def test_workspace_rejects_benchmark_pattern_for_wrong_artifact_class(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            self.create_valid_workspace(root)
            benchmark_path = root / ".docsmith" / "benchmark" / "solution-brief.json"
            benchmark = json.loads((ASSETS / "benchmark.example.json").read_text())
            benchmark["benchmark_id"] = "solution-brief-benchmark"
            benchmark["target_artifact_classes"] = ["solution-brief"]
            benchmark["references"][0]["id"] = "ref-solution-brief"
            benchmark["citations"][0]["id"] = "cite-solution-brief"
            benchmark["citations"][0]["reference_id"] = "ref-solution-brief"
            benchmark["adopted_patterns"][0]["id"] = "pattern-solution-only"
            benchmark["adopted_patterns"][0]["citation_ids"] = ["cite-solution-brief"]
            self.write_json(benchmark_path, benchmark)
            plan_path = root / ".docsmith" / "plans" / "apply-setting-guide.json"
            plan = json.loads(plan_path.read_text())
            plan["benchmark_pattern_ids"] = ["pattern-solution-only"]
            self.write_json(plan_path, plan)
            result = self.run_cli("validate", root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("does not target artifact class 'cookbook'", result.stderr)

    def test_workspace_rejects_unknown_gap_links(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            self.create_valid_workspace(root)
            evidence_path = root / ".docsmith" / "evidence" / "example-feature.json"
            evidence = json.loads(evidence_path.read_text())
            evidence["gaps"] = ["missing-gap"]
            self.write_json(evidence_path, evidence)
            result = self.run_cli("validate", root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unknown gap ID", result.stderr)

    def test_technical_whitepaper_cannot_be_created_by_relabeling_generic_plan(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "plan.json"
            plan = json.loads((ASSETS / "plan.example.json").read_text())
            plan["artifact_class"] = "technical-whitepaper"
            plan["verification"] = {
                "mode": "decision",
                "clean_environment": False,
                "decision_check": "The reader can state the supported decision.",
                "counter_case": "The reader can identify when another approach fits better.",
                "evidence_check": "The reader can trace material assertions to evidence."
            }
            self.write_json(path, plan)
            result = self.run_cli("plan", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("contract", result.stderr)

    def test_bounded_procedure_is_a_supported_artifact_class(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "plan.json"
            plan = json.loads((ASSETS / "plan.example.json").read_text())
            plan["artifact_class"] = "procedure"
            self.write_json(path, plan)
            result = self.run_cli("plan", path)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_bounded_plan_cannot_be_relabelled_as_administrator_manual(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "plan.json"
            plan = json.loads((ASSETS / "plan.example.json").read_text())
            plan["artifact_class"] = "administrator-manual"
            self.write_json(path, plan)
            result = self.run_cli("plan", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("administrator-manual requires an artifact-specific contract", result.stderr)

    def test_decision_mode_whitepaper_records_pass(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "whitepaper-project"
            self.create_valid_workspace(root)
            plan_path = root / ".docsmith" / "plans" / "apply-setting-guide.json"
            review_path = root / ".docsmith" / "reviews" / "apply-setting-guide.json"
            plan = json.loads(plan_path.read_text())
            plan["artifact_class"] = "technical-whitepaper"
            plan["benchmark_pattern_ids"] = []
            plan["verification"] = {
                "mode": "decision",
                "clean_environment": False,
                "decision_check": "The reader can state the supported architecture decision.",
                "counter_case": "The reader can name a condition favoring an alternative.",
                "evidence_check": "The reader can trace every material assertion to evidence."
            }
            plan["contract"] = {
                "thesis": "A bounded architecture can reduce operator error under the stated conditions.",
                "decision_maker": "technical architect",
                "evidence_method": "Versioned observations, tests, and cited primary external sources.",
                "threat_failure_model": "Evaluate unauthorized change, stale state, and control unavailability.",
                "alternatives": ["Retain the existing manual control."],
                "limitations": ["The evidence covers one declared version and scenario."],
                "architecture_flows": ["Identity, change approval, application, and audit flow."]
            }
            self.write_json(plan_path, plan)

            review = json.loads(review_path.read_text())
            review["review_mode"] = "decision"
            review["reader_test"] = {
                "completed": True,
                "elapsed_minutes": 24,
                "unexplained_terms": [],
                "missing_inputs": [],
                "backtracks": [],
                "ui_mismatches": [],
                "screenshot_findings": [],
                "decision_supported": True,
                "alternatives_identified": True,
                "limitations_identified": True,
                "evidence_chain_understood": True
            }
            self.write_json(review_path, review)
            result = self.run_cli("validate", root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("STRUCTURALLY OK", result.stdout)
            self.assertIn("not publication approval", result.stdout)

    def test_profile_reports_missing_configured_path_without_creating_it(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            result = self.run_cli("init", root)
            self.assertEqual(result.returncode, 0, result.stderr)
            profile_path = root / ".docsmith" / "project.json"
            profile = json.loads(profile_path.read_text())
            profile["evidence"]["source_roots"] = ["missing-source-root"]
            self.write_json(profile_path, profile)
            validation = self.run_cli("profile", profile_path)
            self.assertNotEqual(validation.returncode, 0)
            self.assertIn("evidence.source_roots[0]", validation.stderr)
            self.assertFalse((root / "missing-source-root").exists())

    def test_verified_visual_requires_existing_original(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            self.create_valid_workspace(root)
            visual_path = root / ".docsmith" / "visuals" / "applied-state.json"
            visual = json.loads(visual_path.read_text())
            visual["status"] = "verified"
            visual["source_path"] = "docs/evidence/missing-original.png"
            self.write_json(visual_path, visual)
            result = self.run_cli("validate", root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("verified source does not exist", result.stderr)

    def test_visual_traceability_is_bidirectional(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            self.create_valid_workspace(root)
            visual_path = root / ".docsmith" / "visuals" / "applied-state.json"
            visual = json.loads(visual_path.read_text())
            visual["artifact_ids"] = ["different-artifact"]
            self.write_json(visual_path, visual)
            result = self.run_cli("validate", root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("no matching artifact plan", result.stderr)
            self.assertIn("does not declare artifact", result.stderr)

    def test_benchmark_rejects_unresolved_citation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "benchmark.json"
            benchmark = json.loads((ASSETS / "benchmark.example.json").read_text())
            benchmark["adopted_patterns"][0]["citation_ids"] = ["missing-citation"]
            self.write_json(path, benchmark)
            result = self.run_cli("benchmark", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unknown citation ID", result.stderr)

    def test_gap_requires_honest_publication_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "gap.json"
            gap = json.loads((ASSETS / "gap.example.json").read_text())
            gap["publishable_boundary"] = ""
            self.write_json(path, gap)
            result = self.run_cli("gap", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("publishable_boundary", result.stderr)

    def test_markdown_gap_requires_json_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            self.create_valid_workspace(root)
            (root / ".docsmith" / "gaps" / "narrative-only.md").write_text("# Gap\n", encoding="utf-8")
            result = self.run_cli("validate", root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("requires a validated JSON record", result.stderr)

    def test_review_rejects_low_score_and_hard_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "review.json"
            review = json.loads((ASSETS / "review.example.json").read_text())
            review["scores"]["reader_success"] = 20
            review["hard_failures"] = ["The procedure requires an undocumented input."]
            self.write_json(path, review)
            result = self.run_cli("review", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("below publication threshold", result.stderr)
            self.assertIn("publication blocked", result.stderr)

    def test_review_rejects_failed_reader_checks(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "review.json"
            review = json.loads((ASSETS / "review.example.json").read_text())
            review["reader_test"]["controlled_failure_recovered"] = False
            self.write_json(path, review)
            result = self.run_cli("review", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("controlled_failure_recovered", result.stderr)

    def test_review_rejects_weak_dimension_even_when_total_is_high(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "review.json"
            review = json.loads((ASSETS / "review.example.json").read_text())
            review["scores"] = {key: 100 for key in docsmith_cli.SCORE_WEIGHTS}
            review["scores"]["editorial_accessibility"] = 60
            self.write_json(path, review)
            result = self.run_cli("review", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("scores.editorial_accessibility", result.stderr)
            self.assertIn("below minimum 70", result.stderr)

    def test_package_has_no_externally_supplied_forbidden_identifiers(self) -> None:
        forbidden = [value.casefold() for value in os.environ.get("DOCSMITH_FORBIDDEN_IDENTIFIERS", "").split(",") if value]
        violations: list[str] = []
        for path in SKILL_ROOT.rglob("*"):
            if not path.is_file() or path.suffix.lower() in {".pyc", ".png", ".jpg", ".jpeg", ".zip"}:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore").casefold()
            for identifier in forbidden:
                if identifier in text:
                    violations.append(f"{path.relative_to(SKILL_ROOT)} contains a forbidden identifier")
        self.assertEqual(violations, [])


if __name__ == "__main__":
    unittest.main()
