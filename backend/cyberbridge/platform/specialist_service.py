"""Authenticated Secure, Verify and Recover specialist routes.

`explain` covers the caller's own workspace with code-owned rules only. `scenario` runs a code-owned synthetic
scenario. With deployment approval and per-request consent, that scenario may use the live pilot through the shared
durable ledger. No workspace record, text or identifier reaches a model on either route.
"""
from ..ai import orchestrator
from ..ai.pilot import Pilot, PilotSettings, provider
from ..config import ConfigurationError
from . import inputs
from .service import MissingRecord


class SpecialistService:
    def __init__(self, platform) -> None:
        self.platform = platform

    def _scope(self, actor: str):
        scope = self.platform.scope(actor)
        if scope is None:
            raise MissingRecord("Finish business onboarding first")
        return scope

    def _pilot(self) -> Pilot | None:
        if self.platform.assistant.pilot is not None:
            return self.platform.assistant.pilot
        try:
            settings = PilotSettings.approved()
        except ConfigurationError:
            return None
        return Pilot(settings, self.platform.store, lambda: provider(settings)) if settings else None

    def allowance(self, scope) -> dict | None:
        pilot = self._pilot()
        return pilot.summary(scope) if pilot else None

    def status(self, actor: str) -> dict:
        scope = self._scope(actor)
        return {"modules": list(orchestrator.MODULES), "live_synthetic": self.platform.assistant.status()["live_synthetic"],
                "scenarios": {key: value["label"] for key, value in orchestrator.SCENARIOS.items()},
                "steps": {key: value.get("steps", []) for key, value in orchestrator.SCENARIOS.items()},
                "policy": orchestrator.POLICY, "allowance": self.allowance(scope)}

    def explain(self, actor: str, data: object) -> dict:
        scope = self._scope(actor)
        data = inputs.fields(data, {"module"})
        module = inputs.choice(data["module"], orchestrator.MODULES, "specialist")
        workspace = self.platform.store.load(scope).workspace
        return orchestrator.explain(orchestrator.business_context(workspace, module), workspace)

    def scenario(self, actor: str, data: object) -> dict:
        scope = self._scope(actor)
        data = inputs.fields(data, {"scenario", "mode"}, {"request_id", "approved"})
        key = inputs.choice(data["scenario"], tuple(orchestrator.SCENARIOS), "scenario")
        mode = inputs.choice(data["mode"], ("rule_based", "live_synthetic"), "mode")
        pack = orchestrator.scenario(key)
        baseline = orchestrator.explain(pack)
        ai = None
        if mode == "live_synthetic":
            inputs.fields(data, {"scenario", "mode", "request_id", "approved"})
            request_id = inputs.operation_id(data["request_id"])
            pilot = self.platform.assistant._live(data)  # Requires deployment approval and `approved: true`.
            ai = orchestrator.run_pilot(pack, pilot, scope, request_id)
        live = ai is not None and ai["status"] != "rule_based"
        return {"scenario": orchestrator.SCENARIOS[key]["label"], "steps": orchestrator.SCENARIOS[key].get("steps", []),
                "synthetic": True, "baseline": baseline, "ai": ai,
                "difference": orchestrator.difference(baseline, ai) if live else None, "allowance": self.allowance(scope)}
