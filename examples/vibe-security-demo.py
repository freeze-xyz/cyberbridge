"""End-to-end evidence for the Vibe Security workflow through the production Lambda adapter, offline.

Runs the acceptance scenario on the in-memory DynamoDB fake with a scripted model (no network, no Bedrock), prints the
transcript and the size of every model request so the per-workflow cost can be estimated. The scripted replies stand in
for a model. They show the pipeline, tools, safeguards and cards working, not the quality of a live model's writing.

Usage: python -B examples/vibe-security-demo.py [--rules]
"""
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tests")]

from cyberbridge.ai.converse import ConverseReply, ToolUse  # noqa: E402
from cyberbridge.ai.pilot import MODEL, Pilot, PilotSettings  # noqa: E402
from cyberbridge.ai.providers import Usage  # noqa: E402
from cyberbridge.platform.dynamo_store import DynamoStore  # noqa: E402
from cyberbridge.platform.lambda_api import lambda_handler  # noqa: E402
from cyberbridge.platform.service import Platform  # noqa: E402
from cyberbridge.platform.storage import workspace_json  # noqa: E402
from test_guest_access import GUEST_CONFIG, guest_event  # noqa: E402
from test_production import FakeDynamo  # noqa: E402

RULES_ONLY = "--rules" in sys.argv
EMAIL = {"kind": "message", "sender": "accounts@supp1ier-payments.example", "identity": "Supplier Sdn Bhd",
         "subject": "Urgent: updated bank details", "trusted_domain": "supplier.example",
         "body": "Please update our bank account today. Enter your email password to confirm: https://supp1ier-payments.example/login"}


class Scripted:
    def __init__(self):
        self.sizes = []
        self.replies = [
            [("get_business_context", {}), ("check_message", {"artifact": "a2"}), ("check_url", {"artifact": "a1"}),
             ("triage_incident", {"exposures": ["credentials"], "symptoms": ["payment", "login"]}),
             ("propose_incident", {"exposures": ["credentials"], "symptoms": ["payment", "login"]})],
            "1. Change your email password from a clean device and sign out other sessions now.\n2. Do not pay the new bank "
            "details. Call the supplier on the number you already have.\nThe review observed a sender domain that differs from "
            "your supplier and a request for sign-in details. That is my interpretation of the signs, not proof of fraud. "
            "Your records show no second sign-in step. I have prepared an action for you to confirm.",
            [("get_business_context", {})],
            "Good. When you finish a checklist step, tell me and I will prepare it for confirmation.",
            None,  # filled at runtime with the step alias
            "I have prepared two actions for you to confirm: the finished step and your new Secure answer.",
        ]

    def converse(self, request):
        self.sizes.append(request.size())
        reply = self.replies.pop(0)
        if isinstance(reply, str):
            return ConverseReply(reply, (), "end_turn", Usage(3900, 260))
        return ConverseReply("", tuple(ToolUse(f"tu{i}", name, args) for i, (name, args) in enumerate(reply)), "tool_use", Usage(2600, 180))


def main():
    client = FakeDynamo()
    store = DynamoStore(client, "synthetic-table")
    model = Scripted()
    pilot = Pilot(PilotSettings(model=MODEL, max_output=512, requests=100, budget=1_000_000, per_workspace=6), store, lambda: None, lambda: model)
    platform = Platform(store, pilot=pilot, chat_ai=not RULES_ONLY)

    def call(method, path, body=None, token=None):
        with patch.dict(os.environ, GUEST_CONFIG | {"CB_GUEST_SESSIONS_PER_HOUR": "50"}, clear=True), \
             patch("cyberbridge.platform.lambda_api._production_platform", return_value=platform):
            response = lambda_handler(guest_event(method, path, body, token=token), None)
        body = json.loads(response["body"])
        assert response["statusCode"] == 200, (path, body)
        return body

    def show(label, turn):
        print(f"\n=== {label}: mode={turn['mode']} reason={turn['reason']} calls={turn['usage'] and turn['usage']['model_calls']}")
        if turn["emergency"]["urgent"]:
            print("URGENT (code-owned):", *turn["emergency"]["steps"], sep="\n  - ")
        for block in turn["blocks"]:
            if block["type"] == "text":
                print(f"[{block['provenance']}] {block['text']}")
            else:
                print(f"  tool {block['tool']} ({block['selected_by']}, {block['status']}, {block['provenance']}): {block['summary']}")
        for card in turn["action_cards"]:
            print(f"  card {card['card_id']} {card['type']}: {card['title']} [needs confirmation]")

    token = call("POST", "/api/guest/session", {})["token"]
    questions = call("GET", "/api/guest/secure", token=token)["secure"]["questionnaire"]["questions"]
    call("POST", "/api/guest/secure/assessments", {"request_id": uuid4().hex,
         "answers": {q["key"]: "no" if q["key"] == "mfa" else "yes" for q in questions}}, token)
    print("Baseline Secure check recorded (self-reported): second sign-in step is off.")
    print("Chat status:", json.dumps(call("GET", "/api/guest/chat/status", token=token)["ai"]))
    chat = call("POST", "/api/guest/chat/conversations", {"locale": "en"}, token)["conversation_id"]

    def turn(message, **extra):
        return call("POST", f"/api/guest/chat/conversations/{chat}/turns",
                    {"request_id": uuid4().hex, "message": message, "consent": True, **extra}, token)

    first = turn("Our supplier emailed new bank details. I typed our email password into the link "
                 "https://supp1ier-payments.example/login. What should we do?", artifacts=[EMAIL])
    show("Turn 1", first)
    print("Redactions:", first["redactions"], "| stored user text:", first["user_text"][:90], "...")
    card = next(item for item in first["action_cards"] if item["type"] == "create_incident")
    saved = call("POST", f"/api/guest/chat/conversations/{chat}/cards/{card['card_id']}/confirm", {"request_id": uuid4().hex}, token)
    print(f"\nConfirmed {card['card_id']}: {saved['result']} -> follow-up:", [item["title"] for item in saved["next_cards"]])

    second = turn("I changed the password from my laptop.")
    show("Turn 2", second)
    context = next((b for b in second["blocks"] if b.get("tool") == "get_business_context" and b["data"]), None) if not RULES_ONLY else None
    step = context["data"]["incidents"][0]["steps"][0]["alias"] if context else None
    if step:
        model.replies[0] = [("propose_action_update", {"action": step, "status": "done"}),
                            ("propose_reassessment", {"answers": {"mfa": "yes"}, "incident": "i1"})]
    third = turn("Step one is done and we turned on 2-step verification.")
    show("Turn 3", third)
    for item in third["action_cards"]:
        result = call("POST", f"/api/guest/chat/conversations/{chat}/cards/{item['card_id']}/confirm", {"request_id": uuid4().hex}, token)
        print(f"Confirmed {item['card_id']} ({item['type']}): {result['result']}")

    secure = call("GET", "/api/guest/secure", token=token)["secure"]
    mfa = next(item for item in secure["issues"] if item["key"] == "mfa")
    report = call("GET", "/api/guest/reports/summary", token=token)
    print("\n=== Outcome")
    print("Secure MFA:", mfa["status"], f"({mfa['provenance']})")
    print("Recover:", [(item["title"], item["progress"]) for item in report["recover"]])
    print("Report headline:", report["executive_summary"]["headline"])
    print("Report basis:", report["executive_summary"]["basis"])
    print("Improvements verified:", report["improvements"]["verified"], "| self-reported:", report["improvements"]["self_reported"])
    workspace = platform.current(platform.chat.platform.store.guest_actor(__import__("hashlib").sha256(token.encode()).hexdigest(), 0))
    print("\nWorkspace item size after the workflow:", len(workspace_json(workspace).encode()), "bytes (limit 280000)")
    if model.sizes:
        print("Model request sizes (characters, incl. system and tools):", model.sizes)


if __name__ == "__main__":
    main()
