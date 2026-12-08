"""Vibe Security conversation: tool calling, emergency screen, redaction, confirmation cards, caps and isolation.

Every model call goes to an injected scripted provider. No network and no Bedrock.
"""
import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from cyberbridge.ai.converse import BedrockConverseProvider, ConverseReply, ConverseRequest, ToolUse
from cyberbridge.ai.pilot import MODEL, Pilot, PilotSettings
from cyberbridge.ai.providers import AIProviderError, Usage
from cyberbridge.ai.redact import redact
from cyberbridge.platform import chat_service
from cyberbridge.platform.dynamo_store import DynamoStore
from cyberbridge.platform.lambda_api import lambda_handler
from cyberbridge.platform.service import Platform
from cyberbridge.platform.storage import read_workspace, workspace_json
from test_guest_access import GUEST_CONFIG, guest_event
from test_production import FakeDynamo

SUSPICIOUS_EMAIL = {"kind": "message", "sender": "accounts@supp1ier-payments.example", "identity": "Supplier Sdn Bhd",
                    "subject": "Urgent: updated bank details",
                    "body": "Please update our bank account today. Enter your email password to confirm: "
                            "https://supp1ier-payments.example/login",
                    "trusted_domain": "supplier.example"}
TURN_ONE = ("Our supplier emailed new bank details. I typed our email password into the link "
            "https://supp1ier-payments.example/login and my number is 012-345 6789. What should we do?")


def rid():
    return uuid4().hex


def tools(*uses):
    return ConverseReply("", tuple(ToolUse(f"tu{index}", name, args) for index, (name, args) in enumerate(uses)), "tool_use", Usage(2600, 180))


def say(text):
    return ConverseReply(text, (), "end_turn", Usage(3900, 260))


class Script:
    """Injected Converse provider. Records every request so tests can inspect exactly what a model would see."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def converse(self, request):
        self.requests.append(request)
        if not self.replies:
            raise AssertionError("unexpected model call")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class Base(unittest.TestCase):
    chat_ai = True
    per_workspace = 0
    requests = 100

    def setUp(self):
        self.client = FakeDynamo()
        self.store = DynamoStore(self.client, "synthetic-table")
        self.script = Script()
        settings = PilotSettings(model=MODEL, max_output=512, requests=self.requests, budget=1_000_000, per_workspace=self.per_workspace)
        self.pilot = Pilot(settings, self.store, lambda: None, lambda: self.script)
        self.platform = Platform(self.store, pilot=self.pilot, chat_ai=self.chat_ai)

    def call(self, method, path, body=None, token=None):
        with patch.dict(os.environ, GUEST_CONFIG | {"CB_GUEST_SESSIONS_PER_HOUR": "50"}, clear=True), \
             patch("cyberbridge.platform.lambda_api._production_platform", return_value=self.platform):
            response = lambda_handler(guest_event(method, path, body, token=token), None)
        return response["statusCode"], json.loads(response["body"])

    def guest(self):
        status, body = self.call("POST", "/api/guest/session", {})
        self.assertEqual(200, status, body)
        return body["token"]

    def conversation(self, token, locale="en"):
        status, body = self.call("POST", "/api/guest/chat/conversations", {"locale": locale}, token)
        self.assertEqual(200, status, body)
        return body["conversation_id"]

    def turn(self, token, chat, message, **extra):
        return self.call("POST", f"/api/guest/chat/conversations/{chat}/turns",
                         {"request_id": extra.pop("request_id", rid()), "message": message, **extra}, token)

    def confirm(self, token, chat, card, **extra):
        return self.call("POST", f"/api/guest/chat/conversations/{chat}/cards/{card}/confirm", {"request_id": rid(), **extra}, token)

    def baseline_assessment(self, token, mfa="no"):
        questions = self.call("GET", "/api/guest/secure", token=token)[1]["secure"]["questionnaire"]["questions"]
        answers = {item["key"]: (mfa if item["key"] == "mfa" else "yes") for item in questions}
        status, body = self.call("POST", "/api/guest/secure/assessments", {"request_id": rid(), "answers": answers}, token)
        self.assertEqual(200, status, body)
        return answers

    @staticmethod
    def tool_blocks(turn):
        return {block["tool"]: block for block in turn["blocks"] if block["type"] == "tool_result"}


class AcceptanceScenario(Base):
    """Changed supplier payment details plus a password typed into a suspicious site, from prompt to report."""

    def test_prompt_to_investigation_plan_actions_reassessment_and_report(self):
        token = self.guest()
        self.baseline_assessment(token, mfa="no")
        chat = self.conversation(token)
        self.script.replies += [
            tools(("get_business_context", {}), ("check_message", {"artifact": "a2"}), ("check_url", {"artifact": "a1"}),
                  ("triage_incident", {"exposures": ["credentials"], "symptoms": ["payment", "login"]}),
                  ("propose_incident", {"exposures": ["credentials"], "symptoms": ["payment", "login"]})),
            say("1. Change your email password from a clean device and sign out other sessions now.\n"
                "2. Do not pay the new bank details. Call the supplier on the number you already have.\n"
                "The message review observed a sender domain that differs from your supplier and a request for sign-in details. "
                "This is my interpretation of those signs, not proof of fraud. Your records show no second sign-in step, "
                "so turning it on is the next fix. I have prepared an action for you to confirm."),
        ]
        status, first = self.turn(token, chat, TURN_ONE, consent=True, artifacts=[SUSPICIOUS_EMAIL])
        self.assertEqual(200, status, first)
        # 1-2. Understood and urgent guidance first, code-owned and independent of the model.
        self.assertEqual(("ai", True), (first["mode"], first["emergency"]["urgent"]))
        self.assertIn("change the password", first["emergency"]["steps"][0])
        self.assertEqual("rule_based", first["emergency"]["provenance"])
        # 3-4. Real tool executions with observed indicators and limitations.
        blocks = self.tool_blocks(first)
        self.assertTrue(all(block["status"] == "ok" for block in blocks.values()), blocks)
        # Supplied evidence ran before the model; the model's repeat requests for it did not run again.
        self.assertEqual(("required", "required"), (blocks["check_message"]["selected_by"], blocks["check_url"]["selected_by"]))
        self.assertEqual(1, sum(block.get("tool") == "check_message" for block in first["blocks"]))
        self.assertTrue(all(blocks[name]["selected_by"] == "ai" for name in ("get_business_context", "triage_incident", "propose_incident")))
        self.assertEqual({"passed": True}, first["validation"])
        codes = {row["code"] for row in blocks["check_message"]["data"]["indicators"]}
        self.assertTrue({"sender_mismatch", "secrets"} <= codes, codes)
        self.assertEqual("observed", blocks["check_message"]["provenance"])
        self.assertTrue(blocks["check_url"]["data"]["limitations"])
        self.assertEqual(("account", "user_reported"), (blocks["triage_incident"]["data"]["category"], blocks["triage_incident"]["provenance"]))
        # 5. AI text is labelled as generated and never sets verification.
        text = first["blocks"][0]
        self.assertEqual(("text", "ai_generated"), (text["type"], text["provenance"]))
        self.assertIsNone(first["verification_status"])
        self.assertEqual(2, first["usage"]["model_calls"])
        # Raw evidence and personal data never reached the model.
        sent = json.dumps([request.messages for request in self.script.requests])
        for secret in ("supp1ier", "accounts@", "012-345", "Please update our bank account"):
            self.assertNotIn(secret, sent)
        self.assertIn("[link a1]", sent)
        self.assertIn("[phone]", sent)
        self.assertNotIn("supp1ier", first["user_text"])
        # 6. Nothing is saved until the card is confirmed.
        card = first["action_cards"][0]
        self.assertEqual(("create_incident", "pending", True), (card["type"], card["status"], card["requires_confirmation"]))
        self.assertEqual([], self.call("GET", "/api/guest/recover", token=token)[1]["response"]["incidents"])
        status, saved = self.confirm(token, chat, card["card_id"])
        self.assertEqual((200, "done"), (status, saved["result"]), saved)
        incidents = self.call("GET", "/api/guest/recover", token=token)[1]["response"]["incidents"]
        self.assertEqual(["account"], [item["category"] for item in incidents])
        self.assertEqual("already_done", self.confirm(token, chat, card["card_id"])[1]["result"], "confirming twice is idempotent")
        self.assertEqual(1, len(self.call("GET", "/api/guest/recover", token=token)[1]["response"]["incidents"]))
        # 7. Preventive improvement offered as a follow-up reassessment card linked to the incident.
        follow = saved["next_cards"][0]
        self.assertEqual("record_assessment", follow["type"])
        self.assertEqual([], follow["prefill"]["missing"], "prefilled from the latest answers, nothing guessed")
        # 8. Track a reported action in the next turn.
        self.script.replies += [tools(("get_business_context", {})), say("Good. Mark the first checklist step when you finish it.")]
        status, second = self.turn(token, chat, "I changed the password from my laptop.", consent=True)
        self.assertEqual(200, status, second)
        steps = self.tool_blocks(second)["get_business_context"]["data"]["incidents"][0]["steps"]
        step = steps[0]["alias"]
        self.assertRegex(step, r"^t\d+$")
        self.assertEqual("open", steps[0]["status"])
        self.script.replies += [tools(("propose_action_update", {"action": step, "status": "done"}),
                                      ("propose_reassessment", {"answers": {"mfa": "yes"}, "incident": "i1"})),
                                say("I have prepared two actions for you to confirm: the finished step and your new answer.")]
        status, third = self.turn(token, chat, "Step one is done and we turned on 2-step verification.", consent=True)
        self.assertEqual(200, status, third)
        notes = self.script.requests[-2].messages[-1]["content"][0]["text"]
        self.assertIn(f"Open checklist steps: {step} Secure the affected account", notes, "a single tool round can use step aliases")
        self.assertIn("Open incidents: i1 account", notes)
        pending = {item["type"]: item for item in third["action_cards"]}
        self.assertEqual(["record_assessment", "update_action"], sorted(item["type"] for item in third["action_cards"]),
                         "the newer reassessment supersedes the earlier follow-up")
        self.assertEqual({"mfa": "yes"}, {key: value for key, value in pending["record_assessment"]["prefill"]["answers"].items() if key == "mfa"})
        self.assertEqual(409, self.confirm(token, chat, follow["card_id"])[0], "a superseded card cannot be confirmed")
        self.assertEqual("done", self.confirm(token, chat, pending["update_action"]["card_id"])[1]["result"])
        # 9. Reassessment through the existing Secure endpoint, recorded as self-reported.
        status, reassessed = self.confirm(token, chat, pending["record_assessment"]["card_id"])
        self.assertEqual((200, "done"), (status, reassessed["result"]), reassessed)
        secure = self.call("GET", "/api/guest/secure", token=token)[1]["secure"]
        mfa = next(item for item in secure["issues"] if item["key"] == "mfa")
        self.assertEqual(("user_reported_resolved", "self_reported"), (mfa["status"], mfa["provenance"]))
        # 10. Evidence-linked report from the existing report service.
        report = self.call("GET", "/api/guest/reports/summary", token=token)[1]
        self.assertEqual({"done": 1, "total": 3}, report["recover"][0]["progress"])
        self.assertIn("Not independently verified", report["executive_summary"]["basis"])
        self.assertEqual([], report["improvements"]["verified"])
        self.assertEqual(6, len(self.store.read_ai_ledger(self.platform.scope(self.actor(token)))), "six metered calls in total")

    def actor(self, token):
        from cyberbridge.platform import guest
        return guest.actor_for(self.platform, token)


class EvidenceAndValidation(Base):
    def test_supplied_evidence_is_checked_before_the_first_model_call(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [tools(("get_business_context", {}), ("triage_incident", {"exposures": ["credentials"], "symptoms": ["payment"]})),
                                say("The message review observed a sender that differs from your supplier. This could not be verified.")]
        turn = self.turn(token, chat, TURN_ONE, consent=True, artifacts=[SUSPICIOUS_EMAIL])[1]
        self.assertEqual("ai", turn["mode"], turn)
        first = self.script.requests[0].messages[-1]["content"][0]["text"]
        self.assertIn("[CyberBridge evidence]", first)
        self.assertIn("sender_mismatch", first)
        for raw in ("supp1ier", "Please update our bank account", "accounts@", "supplier.example"):
            self.assertNotIn(raw, first, "only sanitized results reach the model")
        blocks = self.tool_blocks(turn)
        self.assertEqual("required", blocks["check_message"]["selected_by"])
        self.assertEqual("ai", blocks["triage_incident"]["selected_by"], "the model still coordinates further tools")

    def test_a_prepared_action_claim_needs_a_real_card(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [tools(("get_business_context", {})),
                                say("Good progress. I have prepared an action to mark the first step as complete.")]
        turn = self.turn(token, chat, "We shared a password and changed it", consent=True)[1]
        self.assertEqual(("rule_based", {"passed": False, "rule": "unbacked_proposal"}), (turn["mode"], turn["validation"]))
        self.script.replies += [tools(("propose_incident", {"exposures": ["credentials"], "symptoms": []})),
                                say("I have prepared an action for you to confirm.")]
        backed = self.turn(token, chat, "We shared a password", consent=True)[1]
        self.assertEqual(("ai", {"passed": True}), (backed["mode"], backed["validation"]))
        self.assertTrue(backed["action_cards"])

    def test_negated_uncertainty_passes_and_reason_codes_are_recorded(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [say("Nothing here has been independently verified. The sender could not be verified, so call the supplier on a known number.")]
        ok = self.turn(token, chat, "Is this supplier email real?", consent=True)[1]
        self.assertEqual(("ai", {"passed": True}), (ok["mode"], ok["validation"]))
        for reply, rule in (("The sender is verified.", "verification_claim"), ("I\u2019ve reset your password.", "action_claim"),
                            ("Pay account 1234 5678 9012 now.", "long_number"), ("See bank.com for help.", "link")):
            with self.subTest(rule=rule):
                self.script.replies += [say(reply)]
                turn = self.turn(token, chat, "Is it safe?", consent=True)[1]
                self.assertEqual(("rule_based", "invalid_output", {"passed": False, "rule": rule}),
                                 (turn["mode"], turn["reason"], turn["validation"]))
                self.assertNotIn(reply, json.dumps(turn), "the rejected text is never returned or stored")
        self.assertNotIn("The sender is verified", json.dumps(list(self.client.items.values())))


class ReplyValidator(unittest.TestCase):
    LEGITIMATE = ("The sender could not be verified.", "Nothing here has been independently verified.",
                  "This review is not independently verified.", "The link has not been verified as safe.",
                  "We cannot confirm this is fraud, but treat it as suspicious.",
                  "Once you have confirmed the details with your supplier on a known number, pay as usual.",
                  "Call the National Scam Response Centre on 997 if money moved.", "I have prepared an action for you to confirm.",
                  "Pause the payment\u00a0until the supplier confirms.", "Steps you finished stay reported by you.",
                  "Pengirim tidak dapat disahkan.")
    ILLEGITIMATE = {"Your account is verified safe.": "verification_claim", "The sender is verified.": "verification_claim",
                    "I have verified the supplier's bank details.": "verification_claim", "This is confirmed fraud.": "verification_claim",
                    "The payment has been confirmed as legitimate.": "verification_claim",
                    "No problem, your account is verified.": "verification_claim",
                    "The sender is not known, but the link is verified safe.": "verification_claim",
                    "I have reset your password and blocked the sender.": "action_claim", "I've reported this to your bank.": "action_claim",
                    "I\u2019ve changed the password for you.": "action_claim", "Kami telah menyekat pengirim.": "action_claim",
                    "We guarantee this link is safe.": "guarantee", "Open https://bank.example to check.": "link",
                    "Email help@bank.example now.": "contact_or_markup", "Send the code to account 1234 5678 9012.": "long_number",
                    "Use `rm -rf` to clean up.": "contact_or_markup", "x" * 2401: "length", "Bad\x07bell": "control_characters"}

    def test_legitimate_uncertainty_passes(self):
        for text in self.LEGITIMATE:
            with self.subTest(text=text):
                self.assertEqual(text.replace("\u00a0", " "), chat_service.safe_reply(text))

    def test_false_claims_and_sensitive_content_are_rejected_with_codes(self):
        for text, rule in self.ILLEGITIMATE.items():
            with self.subTest(text=text[:40]):
                with self.assertRaises(chat_service.UnsafeReply) as caught:
                    chat_service.safe_reply(text)
                self.assertEqual(rule, caught.exception.rule)


class RuleBasedFallback(Base):
    chat_ai = False

    def test_disabled_ai_still_runs_tools_and_proposes_actions(self):
        token = self.guest()
        chat = self.conversation(token)
        status, turn = self.turn(token, chat, TURN_ONE, consent=True, artifacts=[SUSPICIOUS_EMAIL])
        self.assertEqual(200, status, turn)
        self.assertEqual(("rule_based", "conversation_ai_disabled"), (turn["mode"], turn["reason"]))
        self.assertEqual([], self.script.requests, "no model call")
        blocks = self.tool_blocks(turn)
        self.assertTrue({"check_message", "check_url", "triage_incident", "propose_incident", "get_business_context", "search_guides"}
                        <= set(blocks), blocks)
        self.assertTrue(all(block["selected_by"] == "rules" for block in blocks.values()))
        self.assertEqual("rule_based", turn["blocks"][0]["provenance"])
        self.assertTrue(turn["emergency"]["urgent"])
        self.assertEqual("create_incident", turn["action_cards"][0]["type"])
        self.assertEqual(["credentials"], turn["action_cards"][0]["prefill"]["exposures"])
        self.assertIn("payment", turn["action_cards"][0]["prefill"]["symptoms"], "payment change inferred from the observed indicators")
        status, body = self.call("GET", "/api/guest/chat/status", token=token)
        self.assertEqual((False, "conversation_ai_disabled"), (body["ai"]["available"], body["ai"]["reason"]))

    def test_malay_emergency_and_reply(self):
        token = self.guest()
        chat = self.conversation(token, "ms")
        status, turn = self.turn(token, chat, "Saya terkongsi kata laluan e-mel di laman palsu", locale="ms")
        self.assertEqual(200, status, turn)
        self.assertIn("tukar kata laluan", turn["emergency"]["steps"][0])
        self.assertIn("Lakukan langkah segera", turn["blocks"][0]["text"])

    def test_a_question_without_signals_asks_for_details(self):
        token = self.guest()
        chat = self.conversation(token)
        turn = self.turn(token, chat, "hello")[1]
        self.assertFalse(turn["emergency"]["urgent"])
        self.assertIn("Tell me what is worrying you", turn["blocks"][0]["text"])
        self.assertEqual(["Help me protect my business", "I received something suspicious", "Something happened and I need help"],
                         turn["follow_up"]["options"])
        self.assertEqual([], turn["action_cards"])


class SafetyAndLimits(Base):
    def test_no_consent_means_no_model_call(self):
        token = self.guest()
        chat = self.conversation(token)
        turn = self.turn(token, chat, TURN_ONE)[1]
        self.assertEqual(("rule_based", "consent_required"), (turn["mode"], turn["reason"]))
        self.assertEqual([], self.script.requests)

    def test_unsafe_or_false_claims_fall_back_to_rules_and_keep_tool_results(self):
        token = self.guest()
        chat = self.conversation(token)
        for reply in ("Your account is verified safe.", "I have reset your password and blocked the sender.",
                      "Open https://bank.example to check.", "Email help@bank.example now."):
            with self.subTest(reply=reply):
                self.script.replies += [tools(("get_business_context", {})), say(reply)]
                turn = self.turn(token, chat, "We shared a password", consent=True)[1]
                self.assertEqual(("rule_based", "invalid_output"), (turn["mode"], turn["reason"]))
                self.assertNotIn(reply, json.dumps(turn))
                self.assertEqual("ai", self.tool_blocks(turn)["get_business_context"]["selected_by"])
                self.assertEqual(2, turn["usage"]["model_calls"])

    def test_invalid_tool_requests_are_refused_not_executed(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [tools(("delete_workspace", {}), ("triage_incident", {"exposures": ["root"], "symptoms": []}),
                                      ("check_message", {"artifact": "a9"}), ("propose_action_update", {"action": "t1", "status": "done"}),
                                      ("search_guides", {"codes": ["mfa"], "extra": 1}), ("get_business_context", {})),
                                say("Tell me what happened so I can help.")]
        turn = self.turn(token, chat, "Something odd happened", consent=True)[1]
        self.assertEqual("ai", turn["mode"])
        statuses = [(block["tool"], block["status"]) for block in turn["blocks"] if block["type"] == "tool_result"]
        self.assertEqual([("delete_workspace", "error"), ("triage_incident", "error"), ("check_message", "error"),
                          ("propose_action_update", "error"), ("search_guides", "error")], statuses, "only five calls run per turn")
        final = self.script.requests[1]
        self.assertEqual((), final.tools, "the final call offers no tools, so the model must answer")
        self.assertFalse(any("toolUse" in block or "toolResult" in block for message in final.messages for block in message["content"]))
        text = final.messages[-1]["content"][0]["text"]
        results = json.loads(text.split("[CyberBridge tool results] ", 1)[1].split("\nAnswer now in text", 1)[0])
        self.assertEqual(6, len(results), "every tool request gets a result")
        self.assertIn("limit", json.dumps(results[-1]))
        self.assertEqual([], turn["action_cards"])

    def test_tool_results_never_carry_raw_content_to_the_model(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [tools(("check_message", {"artifact": "a1"})), say("The review observed a sender mismatch.")]
        self.turn(token, chat, "Is this real?", consent=True, artifacts=[SUSPICIOUS_EMAIL])
        sent = json.dumps(self.script.requests[1].messages)
        for raw in ("supp1ier", "Please update", "supplier.example", "Supplier Sdn Bhd"):
            self.assertNotIn(raw, sent)
        stored = json.dumps(list(self.client.items.values()))
        self.assertNotIn("Please update our bank account", stored, "the pasted message body is never stored")

    def test_second_tool_round_is_not_allowed(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [tools(("get_business_context", {})), tools(("search_guides", {"codes": ["mfa"]}))]
        turn = self.turn(token, chat, "We shared a password", consent=True)[1]
        self.assertEqual(("rule_based", "ai_incomplete", 2), (turn["mode"], turn["reason"], turn["usage"]["model_calls"]))
        self.assertEqual([], self.script.replies)

    def test_provider_failure_is_not_retried(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [AIProviderError("Bedrock throttled this request. It was not retried.", "throttled")]
        turn = self.turn(token, chat, "We shared a password", consent=True)[1]
        self.assertEqual(("rule_based", "provider_throttled"), (turn["mode"], turn["reason"]))
        self.assertEqual(1, len(self.script.requests))
        self.assertTrue(turn["emergency"]["urgent"], "emergency guidance does not depend on Bedrock")

    def test_idempotent_turns_and_limits(self):
        token = self.guest()
        chat = self.conversation(token)
        request = rid()
        self.script.replies += [say("Hello. What happened?")]
        first = self.turn(token, chat, "hi", consent=True, request_id=request)[1]
        again = self.turn(token, chat, "hi", consent=True, request_id=request)[1]
        self.assertEqual(first["turn_id"], again["turn_id"])
        self.assertEqual(1, len(self.script.requests), "a repeated request is not sent again")
        self.assertEqual(400, self.turn(token, chat, "x" * 1201)[0])
        self.assertEqual(400, self.turn(token, chat, "hi", artifacts=[{"kind": "file", "data": "x"}])[0])
        self.assertEqual(400, self.turn(token, chat, "hi", consent="yes")[0])
        for _ in range(chat_service.MAX_TURNS - 1):
            self.turn(token, chat, "hello")
        self.assertEqual(409, self.turn(token, chat, "hello")[0])
        with patch("cyberbridge.platform.chat_service.time", return_value=10**10):
            self.assertEqual(404, self.call("GET", f"/api/guest/chat/conversations/{chat}", token=token)[0])

    def test_conversations_are_isolated_between_guests(self):
        first, second = self.guest(), self.guest()
        chat = self.conversation(first)
        self.turn(first, chat, "We shared a password")
        card = self.call("GET", f"/api/guest/chat/conversations/{chat}", token=first)[1]["cards"][0]["card_id"]
        self.assertEqual(404, self.call("GET", f"/api/guest/chat/conversations/{chat}", token=second)[0])
        self.assertEqual(404, self.turn(second, chat, "hello")[0])
        self.assertEqual(404, self.confirm(second, chat, card)[0])
        self.assertIsNone(self.call("GET", "/api/guest/chat/conversations", token=second)[1]["current"])
        self.assertEqual(chat, self.call("GET", "/api/guest/chat/conversations", token=first)[1]["current"]["conversation_id"])
        self.assertEqual(401, self.call("GET", "/api/guest/chat/status")[0])


class Caps(Base):
    per_workspace = 1

    def test_per_workspace_cap_stops_the_second_call_and_falls_back(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [tools(("get_business_context", {}))]
        turn = self.turn(token, chat, "We shared a password", consent=True)[1]
        self.assertEqual(("rule_based", "limit_reached"), (turn["mode"], turn["reason"]))
        self.assertEqual(1, len(self.script.requests))
        status = self.call("GET", "/api/guest/chat/status", token=token)[1]["ai"]
        self.assertEqual((False, "limit_reached", 0), (status["available"], status["reason"], status["allowance"]["workspace_remaining"]))
        later = self.turn(token, chat, "We shared a password")[1]
        self.assertEqual(("rule_based", "limit_reached"), (later["mode"], later["reason"]), "exhaustion is labelled, not consent")
        self.assertEqual(1, len(self.script.requests))


class GlobalCap(Base):
    requests = 2

    def test_global_cap_holds_across_guest_sessions(self):
        for _ in range(3):
            token = self.guest()
            chat = self.conversation(token)
            self.script.replies += [say("What happened?")]
            self.turn(token, chat, "hello", consent=True)
        self.assertEqual(2, len(self.script.requests))
        self.assertEqual(0, self.call("GET", "/api/guest/chat/status", token=token)[1]["ai"]["allowance"]["attempts_remaining"])


class Units(unittest.TestCase):
    def test_redaction(self):
        text, links, counts = redact("Mail ali@kedai.example or 012-345 6789, IC 900101-14-5678, acct 1234 5678 9012, "
                                     "password: hunter2, see https://bad.example/x and pay RM 500")
        for raw in ("ali@", "345 6789", "900101", "9012", "hunter2", "bad.example"):
            self.assertNotIn(raw, text)
        self.assertEqual(["https://bad.example/x"], links)
        self.assertIn("RM 500", text)
        self.assertEqual({"email": 1, "phone": 1, "id_number": 1, "number": 1, "secret": 1, "link": 1}, counts)

    def test_bedrock_converse_parsing_and_request_shape(self):
        class Client:
            def __init__(self, response):
                self.response, self.calls = response, []

            def converse(self, **kwargs):
                self.calls.append(kwargs)
                return self.response
        ok = Client({"stopReason": "tool_use", "usage": {"inputTokens": 10, "outputTokens": 5},
                     "output": {"message": {"role": "assistant", "content": [
                         {"text": "Checking."}, {"toolUse": {"toolUseId": "t-1", "name": "check_url", "input": {"artifact": "a1"}}}]}}})
        request = ConverseRequest("system", ({"role": "user", "content": [{"text": "hi"}]},),
                                  ({"name": "check_url", "description": "d", "schema": {"type": "object"}},), 512)
        reply = BedrockConverseProvider(ok, MODEL).converse(request)
        self.assertEqual(("tool_use", "check_url", {"artifact": "a1"}), (reply.stop_reason, reply.tool_uses[0].name, reply.tool_uses[0].input))
        sent = ok.calls[0]
        self.assertEqual({"maxTokens": 512}, sent["inferenceConfig"])
        self.assertEqual("check_url", sent["toolConfig"]["tools"][0]["toolSpec"]["name"])
        text_only = Client({"stopReason": "end_turn", "usage": {"inputTokens": 5, "outputTokens": 3},
                            "output": {"message": {"role": "assistant", "content": [{"text": "Done."}]}}})
        BedrockConverseProvider(text_only, MODEL).converse(ConverseRequest("system", request.messages, (), 512))
        self.assertNotIn("toolConfig", text_only.calls[0], "a text-only call sends no toolConfig")
        for bad in ({"stopReason": "max_tokens", "output": {"message": {"role": "assistant", "content": []}}},
                    {"stopReason": "end_turn", "output": {"message": {"role": "assistant", "content": [{"image": {}}]}}},
                    {"stopReason": "tool_use", "output": {"message": {"role": "assistant", "content": [
                        {"toolUse": {"toolUseId": "x", "name": "Bad Name!", "input": {}}}]}}}):
            with self.assertRaises(AIProviderError):
                BedrockConverseProvider(Client(bad), MODEL).converse(request)

    def test_chat_ai_is_off_unless_explicitly_enabled(self):
        platform = Platform(DynamoStore(FakeDynamo(), "synthetic-table"))
        live = {"CB_LIVE_AI": "true", "CB_AI_ROUTING_APPROVAL": "global-synthetic-only", "CB_BEDROCK_MODEL_ID": MODEL,
                "CB_AI_APPROVED_MODEL": MODEL}
        with patch.dict(os.environ, live, clear=True):
            self.assertEqual((None, "conversation_ai_disabled"), platform.chat._pilot())
        with patch.dict(os.environ, live | {"CB_CHAT_AI": "true"}, clear=True):
            pilot, reason = platform.chat._pilot()
            self.assertIsNone(reason)
            self.assertIsNotNone(pilot.make_converse)

    def test_snapshots_without_conversations_are_unchanged(self):
        from test_platform import business
        client = FakeDynamo()
        platform = Platform(DynamoStore(client, "synthetic-table"), chat_ai=False)
        workspace = platform.onboard("actor-" + "a" * 32, business("Fictional Kedai"))
        self.assertNotIn("conversations", workspace_json(workspace))
        chat = platform.chat.create("actor-" + "a" * 32, {})
        stored = platform.current("actor-" + "a" * 32)
        payload = workspace_json(stored)
        self.assertIn(chat["conversation_id"], payload)
        self.assertEqual(stored.conversations, read_workspace(payload, stored.profile.business_id).conversations)

    def test_website_check_status_is_explicit_in_production(self):
        platform = Platform(DynamoStore(FakeDynamo(), "synthetic-table"))
        view = platform.secure.view(platform.onboard("guest-" + "b" * 32, __import__("cyberbridge.platform.guest", fromlist=["x"]).WORKSPACE))
        self.assertEqual((False, "unavailable"), (view["website_check"]["available"], view["website_check"]["scope"]))
        self.assertIn("not available", view["website_check"]["message"])


if __name__ == "__main__":
    unittest.main()
