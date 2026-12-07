"""Authenticated Secure, Verify and Recover specialist routes.

`explain` covers the caller's own workspace with code-owned rules only. `scenario` runs a code-owned synthetic
scenario. With deployment approval and per-request consent, that scenario may use the live pilot through the shared
durable ledger. No workspace record, text or identifier reaches a model on either route.
"""
from ..ai import orchestrator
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

    def status(self) -> dict:
        return {"modules": list(orchestrator.MODULES), "live_synthetic": self.platform.assistant.status()["live_synthetic"],
                "scenarios": {key: value["label"] for key, value in orchestrator.SCENARIOS.items()}, "policy": orchestrator.POLICY}

    def explain(self, actor: str, data: object) -> dict:
        scope = self._scope(actor)
        data = inputs.fields(data, {"module"})
        module = inputs.choice(data["module"], orchestrator.MODULES, "specialist")
        workspace = self.platform.store.load(scope).workspace
        return orchestrator.explain(orchestrator.business_context(workspace, module))

    def scenario(self, actor: str, data: object) -> dict:
        scope = self._scope(actor)
        data = inputs.fields(data, {"module", "mode"}, {"request_id", "approved"})
        module = inputs.choice(data["module"], orchestrator.MODULES, "specialist")
        mode = inputs.choice(data["mode"], ("rule_based", "live_synthetic"), "mode")
        pack = orchestrator.scenario(module)
        baseline = orchestrator.explain(pack)
        ai = None
        if mode == "live_synthetic":
            inputs.fields(data, {"module", "mode", "request_id", "approved"})
            request_id = inputs.operation_id(data["request_id"])
            pilot = self.platform.assistant._live(data)  # Requires deployment approval and `approved: true`.
            ai = orchestrator.run_pilot(pack, pilot, scope, request_id)
        live = ai is not None and ai["status"] != "rule_based"
        return {"scenario": orchestrator.SCENARIOS[module]["label"], "synthetic": True, "baseline": baseline, "ai": ai,
                "difference": orchestrator.difference(baseline, ai) if live else None}
