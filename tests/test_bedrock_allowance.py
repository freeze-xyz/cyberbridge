"""Raised Bedrock testing allowance: 100 cumulative attempts and an estimated USD 1 cap, with existing usage preserved."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4
from cyberbridge.ai import pilot as pilot_module
from cyberbridge.ai.pilot import (IMAGE_INPUT_RESERVE, MAX_DEPLOYMENT_LIMIT, MAX_ESTIMATE_LIMIT, MODEL, TEXT_INPUT_RESERVE,
                                  Pilot, PilotSettings)
from cyberbridge.ai.providers import Advice, Usage
from cyberbridge.config import ConfigurationError
from cyberbridge.platform.http import dispatch
from cyberbridge.platform.service import Platform
from cyberbridge.platform.sqlite_store import SQLiteStore
from test_phase9d_integration import AI_REPLIES
from test_platform import business
ROOT = Path(__file__).resolve().parent.parent
LIVE_ENV = {"CB_LIVE_AI": "true", "CB_AI_ROUTING_APPROVAL": "global-synthetic-only", "CB_BEDROCK_MODEL_ID": MODEL,
            "CB_AI_APPROVED_MODEL": MODEL, "CB_AI_INPUT_RATE": "1", "CB_AI_OUTPUT_RATE": "5", "CB_AI_MAX_OUTPUT": "512"}
# The single production attempt recorded on 2026-12-07, in the ledger's stored shape.
EXISTING = {"78296d87" + "0" * 56: {"feature": "specialist-recover", "reserved": 6656, "status": "validated", "estimated": 2340,
                                    "input_tokens": 380, "output_tokens": 392, "latency_ms": 2639}}
class Model:
    def __init__(self):
        self.calls, self.lock = 0, threading.Lock()
    def advise(self, request):
        with self.lock:
            self.calls += 1
        return Advice(json.dumps(AI_REPLIES["recover"]), MODEL, simulated=False, usage=Usage(400, 300))
class SettingsTests(unittest.TestCase):
    def test_ceilings_accept_the_approved_allowance_and_reject_more(self):
        with patch.dict(os.environ, LIVE_ENV | {"CB_AI_MAX_REQUESTS": "400", "CB_AI_BUDGET_MICRO_USD": "5000000"}, clear=True):
            settings = PilotSettings.approved()
        self.assertEqual((400, 5_000_000, 512), (settings.requests, settings.budget, settings.max_output))
        for overrides in ({"CB_AI_MAX_REQUESTS": "401"}, {"CB_AI_BUDGET_MICRO_USD": "5000001"},
                          {"CB_AI_MAX_REQUESTS": "0"}, {"CB_AI_BUDGET_MICRO_USD": "0"}, {"CB_AI_MAX_REQUESTS": "ten"}):
            with self.subTest(overrides), patch.dict(os.environ, LIVE_ENV | overrides, clear=True):
                with self.assertRaises(ConfigurationError):
                    PilotSettings.approved()
        self.assertEqual((400, 5_000_000), (MAX_DEPLOYMENT_LIMIT, MAX_ESTIMATE_LIMIT))
    def test_unconfigured_defaults_stay_conservative(self):
        defaults = PilotSettings()
        self.assertEqual((5, 50_000), (defaults.requests, defaults.budget))
        with patch.dict(os.environ, LIVE_ENV, clear=True):
            self.assertEqual((5, 50_000), (PilotSettings.approved().requests, PilotSettings.approved().budget))
    def test_worst_case_reservations_fit_inside_the_estimate_cap(self):
        settings = PilotSettings(model=MODEL, max_output=512, requests=100, budget=1_000_000)
        text, image = settings.reserve(False), settings.reserve(True)
        self.assertEqual((6656, 8704), (text, image))
        self.assertEqual(TEXT_INPUT_RESERVE * 1 + 512 * 5, text)
        self.assertEqual(IMAGE_INPUT_RESERVE * 1 + 512 * 5, image)
        self.assertLessEqual(100 * image, settings.budget, "100 worst-case image attempts stay under USD 1")
    def test_live_toggle_and_routing_approval_are_still_required(self):
        with patch.dict(os.environ, LIVE_ENV | {"CB_LIVE_AI": "false", "CB_AI_MAX_REQUESTS": "100"}, clear=True):
            self.assertIsNone(PilotSettings.approved())
        with patch.dict(os.environ, LIVE_ENV | {"CB_AI_ROUTING_APPROVAL": "", "CB_AI_MAX_REQUESTS": "100"}, clear=True):
            with self.assertRaises(ConfigurationError):
                PilotSettings.approved()
class LedgerTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = SQLiteStore(Path(folder.name) / "allowance.sqlite3")
        self.actor = "dev-allowance"
        Platform(self.store).onboard(self.actor, business("Fictional Melati"))
        self.scope = Platform(self.store).scope(self.actor)
        self.store.mutate_ai_ledger(self.scope, lambda attempts: attempts | EXISTING)
    def pilot(self, model, requests=100, budget=1_000_000):
        return Pilot(PilotSettings(model=MODEL, max_output=512, requests=requests, budget=budget), self.store, lambda: model)
    def attempt(self, platform):
        return dispatch(platform, self.actor, "POST", "/api/ai/scenario", {"scenario": "account_exposure", "mode": "live_synthetic",
                                                                           "request_id": uuid4().hex, "approved": True})
    def test_existing_usage_is_preserved_and_counted(self):
        before = self.pilot(Model()).summary(self.scope)
        self.assertEqual((1, 100, 99, 6656), (before["attempts_used"], before["attempts_limit"], before["attempts_remaining"],
                                              before["reserved_micro_usd"]))
        self.assertEqual(EXISTING, {key: value for key, value in self.store.read_ai_ledger(self.scope).items() if key in EXISTING})
        old = self.pilot(Model(), requests=5, budget=50_000).summary(self.scope)
        self.assertEqual(4, old["attempts_remaining"], "the same ledger reads as 4 left under the old limits")
    def test_cap_of_100_holds_under_concurrency_with_the_existing_record(self):
        model = Model()
        platform = Platform(self.store, pilot=self.pilot(model))
        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(lambda _: self.attempt(platform), range(110)))
        self.assertEqual(99, model.calls, "100 total including the existing production attempt")
        statuses = [result.data["ai"]["status"] for result in results if result.status == 200]
        self.assertEqual(99, statuses.count("requires_review"))
        summary = platform.specialists.allowance(self.scope)
        self.assertEqual((100, 0), (summary["attempts_used"], summary["attempts_remaining"]))
        self.assertIn(list(EXISTING)[0], self.store.read_ai_ledger(self.scope))
    def test_estimated_usd_cap_stops_calls_before_the_attempt_limit(self):
        model = Model()
        platform = Platform(self.store, pilot=self.pilot(model, requests=100, budget=20_000))
        for _ in range(5):
            self.attempt(platform)
        reserved = platform.specialists.allowance(self.scope)["reserved_micro_usd"]
        self.assertLessEqual(reserved, 20_000)
        self.assertLess(model.calls, 5, "the estimate cap stops calls before the attempt limit")
    def test_token_envelope_breach_still_stops_the_whole_pilot(self):
        class Oversized(Model):
            def advise(self, request):
                super().advise(request)
                return Advice(json.dumps(AI_REPLIES["recover"]), MODEL, simulated=False, usage=Usage(400, 900))
        model = Oversized()
        platform = Platform(self.store, pilot=self.pilot(model))
        self.attempt(platform)
        self.attempt(platform)
        self.assertEqual(1, model.calls)
        self.assertEqual(0, platform.specialists.allowance(self.scope)["attempts_remaining"])
class TemplateTests(unittest.TestCase):
    def test_template_exposes_bounded_parameters_with_conservative_defaults(self):
        template = (ROOT / "template.yaml").read_text(encoding="utf-8")
        for name, default, maximum in (("AiMaxRequests", "5", "400"), ("AiBudgetMicroUsd", "50000", "5000000")):
            block = re.search(rf"^  {name}:\n((?:    .*\n)+)", template, re.M)[1]
            self.assertIn(f"Default: {default}", block)
            self.assertIn("MinValue: 1", block)
            self.assertIn(f"MaxValue: {maximum}", block)
        self.assertIn("CB_AI_MAX_REQUESTS: !Sub '${AiMaxRequests}'", template)
        self.assertIn("CB_AI_BUDGET_MICRO_USD: !Sub '${AiBudgetMicroUsd}'", template)
        self.assertIn("CB_AI_MAX_OUTPUT: '512'", template)
        self.assertNotIn("bedrock:*", template)
        self.assertEqual(3, template.count("Action: bedrock:InvokeModel"))
if __name__ == "__main__":
    unittest.main()
