import argparse
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from antigravity_mission_control import jobs, routing


MODELS = [
    {"id": "gemini-3.8-flash-low"},
    {"id": "gemini-3.8-flash-medium"},
    {"id": "gemini-3.8-flash-high"},
    {"id": "gemini-3.1-pro-high"},
    {"id": "claude-sonnet-4-6"},
    {"id": "claude-opus-4-6-thinking"},
    {"id": "gpt-oss-120b-medium"},
]


class RoutingTests(unittest.TestCase):
    def test_a_prefers_role_specific_flash_intensity(self):
        self.assertEqual(routing.select_model("scout", MODELS, strategy="A"), "gemini-3.8-flash-low")
        self.assertEqual(routing.select_model("implementer", MODELS, strategy="A"), "gemini-3.8-flash-medium")

    def test_b_is_quality_first_but_flash_first_for_implementer(self):
        self.assertEqual(routing.select_model("implementer", MODELS, strategy="B"), "gemini-3.8-flash-high")
        self.assertEqual(
            routing.select_model("reviewer", MODELS, avoid_family="gemini", strategy="B"),
            "claude-opus-4-6-thinking",
        )

    def test_agy_1_4_catalog_prefers_argon_high_and_claude_high(self):
        models = [{"id": i} for i in (
            "gemini-4-argon-medium", "gemini-4-argon-high", "gemini-4-argon-low",
            "gemini-3.8-flash-high", "gemini-3.8-flash-medium", "gemini-3.8-flash-low",
            "claude-opus-5-5-low", "claude-opus-5-5-medium", "claude-opus-5-5-high",
            "claude-sonnet-5-5-low", "claude-sonnet-5-5-medium", "claude-sonnet-5-5-high",
            "gpt-oss-120b-medium",
        )]
        for role in ("planner", "reviewer"):
            with self.subTest(role=role):
                self.assertEqual(routing.select_model(role, models, strategy="B"), "gemini-4-argon-high")
        for role in ("planner", "implementer", "reviewer"):
            with self.subTest(role=role):
                self.assertEqual(routing.select_model(role, models, avoid_family="gemini", strategy="B"), "claude-opus-5-5-high")
        self.assertEqual(routing.select_model("scout", models, avoid_family="gemini", strategy="B"), "claude-sonnet-5-5-high")
        for role in ("scout", "implementer"):
            with self.subTest(role=role):
                self.assertEqual(routing.select_model(role, models, strategy="B"), "gemini-3.8-flash-high")
        self.assertEqual(routing.select_model("scout", models, avoid_family="gemini", strategy="A"), "claude-sonnet-5-5-high")
        flashless = [m for m in models if "flash" not in m["id"]]
        self.assertEqual(routing.select_model("implementer", flashless, strategy="A"), "gemini-4-argon-high")

    def test_agy_1_5_9_catalog_prefers_neon_then_carbon_for_planning(self):
        slugs = [f"gemini-4-{series}-{effort}" for series in ("neon", "carbon", "argon", "hydrogen")
                 for effort in ("low", "medium", "high")]
        slugs += ["gemini-4-neon-xhigh", "gemini-4-hydrogen-xhigh", "gemini-pro-orchestrator-neon",
                  "gemini-pro-orchestrator", "gemini-pro-orchestrator-argon", "gemini-3.8-flash-high",
                  "claude-opus-5-5-high", "claude-sonnet-5-5-high", "gpt-oss-120b-medium"]
        models = [{"id": s} for s in slugs]
        for catalog in (models, models[::-1]):
            picks = {(st, r): routing.select_model(r, catalog, strategy=st) for st in "ABC" for r in routing.ROLES}
            for role in ("planner", "reviewer"):
                self.assertEqual(picks["B", role], "gemini-4-neon-high")
            self.assertEqual(picks["B", "implementer"], "gemini-4-hydrogen-high")
            self.assertFalse(any("orchestrator" in p or "xhigh" in p for p in picks.values()))
        no_neon = [m for m in models if "neon-" not in m["id"]]
        self.assertEqual(routing.select_model("reviewer", no_neon, strategy="B"), "gemini-4-carbon-high")
        argon_only = [m for m in no_neon if "carbon-" not in m["id"]]
        self.assertEqual(routing.select_model("planner", argon_only, strategy="B"), "gemini-4-argon-high")
        no_execution = [m for m in models if not any(s in m["id"] for s in ("hydrogen", "flash"))]
        self.assertEqual(routing.select_model("implementer", no_execution, strategy="A"), "gemini-4-neon-high")

    def test_agy_1_5_29_helium_leads_execution_not_planning(self):
        slugs = [f"gemini-{series}-{effort}" for series in ("helium", "4-hydrogen", "4-neon")
                 for effort in ("low", "medium", "high", "xhigh")]
        slugs += ["gemini-4-carbon-low", "gemini-4-carbon-medium", "gemini-4-carbon-high",
                  "gemini-pro-orchestrator-neon", "gemini-pro-orchestrator",
                  "claude-opus-5-5-high", "claude-sonnet-5-5-high"]
        models = [{"id": s} for s in slugs]
        expected = {
            "A": ("gemini-helium-low", *("gemini-helium-medium",) * 3),
            "B": ("gemini-helium-high", "gemini-4-neon-high", "gemini-helium-high", "gemini-4-neon-high"),
            "C": ("gemini-helium-high",) * 4,
        }
        for catalog in (models, models[::-1]):
            for strategy, picks in expected.items():
                for role, slug in zip(routing.ROLES, picks):
                    with self.subTest(strategy=strategy, role=role):
                        self.assertEqual(routing.select_model(role, catalog, strategy=strategy), slug)
        no_helium = [m for m in models if "helium" not in m["id"]]
        self.assertEqual(routing.select_model("implementer", no_helium, strategy="C"), "gemini-4-hydrogen-high")
        # Helium is an execution series: it must not stand in for Neon or Carbon in planning.
        execution_and_claude = [m for m in models if not any(s in m["id"] for s in ("neon", "carbon", "orchestrator"))]
        self.assertEqual(routing.select_model("planner", execution_and_claude, strategy="B"), "claude-opus-5-5-high")

    def test_c_routes_every_role_to_latest_flash_high(self):
        models = MODELS + [{"id": "gemini-3.9-flash-high"}, {"id": "gemini-3.10-flash-high"}]
        for role in routing.ROLES:
            with self.subTest(role=role):
                self.assertEqual(routing.select_model(role, models, strategy="C"), "gemini-3.10-flash-high")

    def test_hydrogen_replaces_flash_across_strategies(self):
        models = MODELS + [{"id": slug} for slug in (
            "gemini-4-hydrogen-low", "gemini-4-hydrogen-medium", "gemini-4-hydrogen-high",
            "gemini-4-hydrogen-xhigh", "gemini-4-argon-high", "gemini-4.9-hydrogen-high",
            "gemini-4.10-hydrogen-high", "gemini-9-hydrogen-preview-high",
        )]
        expected = {
            "A": ("gemini-4-hydrogen-low", *("gemini-4-hydrogen-medium",) * 3),
            "B": ("gemini-4.10-hydrogen-high", "gemini-4-argon-high",
                  "gemini-4.10-hydrogen-high", "gemini-4-argon-high"),
            "C": ("gemini-4.10-hydrogen-high",) * 4,
        }
        for catalog in (models, models[::-1]):
            for strategy, slugs in expected.items():
                for role, slug in zip(routing.ROLES, slugs):
                    with self.subTest(strategy=strategy, role=role):
                        self.assertEqual(routing.select_model(role, catalog, strategy=strategy), slug)
        self.assertEqual(routing.select_model("reviewer", models, "gemini", "B"), "claude-opus-4-6-thinking")
        high_only = [{"id": "gemini-4-hydrogen-high"}, *MODELS]
        self.assertEqual(routing.select_model("scout", high_only), "gemini-4-hydrogen-high")

    def test_strategy_c_honors_approved_flash_after_catalog_upgrade(self):
        hydrogen = {"id": "gemini-4-hydrogen-high"}
        flash = MODELS[2]["id"]
        with tempfile.TemporaryDirectory() as directory:
            prompt = Path(directory) / "prompt.txt"
            prompt.write_text("bounded task")
            args = argparse.Namespace(
                roster_approved=True, model=flash, unrestricted=False,
                unrestricted_approved=False, cwd=directory, prompt_file=str(prompt),
                mode="plan", strategy="C", role="implementer",
                allow_non_high_gemini=False, json_schema=None,
            )
            with patch.object(jobs, "workspace_status", return_value={"trusted": True}), patch.object(
                jobs, "available_models", return_value=[hydrogen, *MODELS],
            ):
                with self.assertRaisesRegex(RuntimeError, "requires the current proposed model"):
                    jobs.prepare_run(args)
                with patch.object(jobs, "validate_approval_binding", return_value={"model": flash}):
                    self.assertEqual(jobs.prepare_run(args)["model"], flash)

    def test_implementer_fallback_order(self):
        for strategy, order in {
            "A": [1, 2, 0, 3, 4, 5, 6],
            "B": [2, 1, 0, 3, 5, 4, 6],
        }.items():
            candidates = list(reversed(MODELS))
            for index in order:
                with self.subTest(strategy=strategy, remaining=len(candidates)):
                    self.assertEqual(routing.select_model("implementer", candidates, strategy=strategy), MODELS[index]["id"])
                candidates.remove(MODELS[index])

    def test_other_non_high_gemini_are_not_proposed(self):
        excluded = [{"id": "gemini-3.1-pro-low"}, {"id": "gemini-3.1-pro-medium"}]
        for strategy in ("A", "B"):
            for role in routing.ROLES:
                with self.subTest(strategy=strategy, role=role):
                    with self.assertRaisesRegex(RuntimeError, "No AGY models"):
                        routing.select_model(role, excluded, strategy=strategy)
                    self.assertEqual(routing.select_model(role, excluded + [MODELS[-1]], strategy=strategy), MODELS[-1]["id"])

    def test_c_rejects_missing_high_and_family_exclusion(self):
        with self.assertRaisesRegex(RuntimeError, "no Gemini Helium, Hydrogen or Flash High"):
            routing.select_model("reviewer", [MODELS[0]], strategy="C")
        with self.assertRaisesRegex(RuntimeError, "does not support --avoid-family"):
            routing.select_model("reviewer", MODELS, avoid_family="gemini", strategy="C")

    def test_non_high_execution_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as directory:
            prompt = Path(directory) / "prompt.txt"
            prompt.write_text("bounded task")
            args = argparse.Namespace(
                roster_approved=True, model=MODELS[1]["id"], unrestricted=False,
                unrestricted_approved=False, cwd=directory, prompt_file=str(prompt),
                mode="plan", strategy="A", role="implementer",
                allow_non_high_gemini=False, json_schema=None,
            )
            with patch.object(jobs, "workspace_status", return_value={"trusted": True}), patch.object(jobs, "available_models", return_value=MODELS):
                with self.assertRaisesRegex(RuntimeError, "requires explicit user confirmation"):
                    jobs.prepare_run(args)
                args.allow_non_high_gemini = True
                self.assertEqual(jobs.prepare_run(args)["model"], args.model)
                args.allow_non_high_gemini = False
                args.model = "gemini-4-hydrogen-xhigh"
                with patch.object(jobs, "available_models", return_value=[{"id": args.model}]):
                    self.assertEqual(jobs.prepare_run(args)["model"], args.model)
                    with self.assertRaisesRegex(RuntimeError, "No AGY models"):
                        routing.select_model("implementer", [{"id": args.model}])


if __name__ == "__main__":
    unittest.main()
