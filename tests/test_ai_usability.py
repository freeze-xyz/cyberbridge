"""Action-oriented conversation: next action and options, capability honesty, reported facts, focus, budget and limits.

All model calls go to an injected scripted provider (no network, no Bedrock). These tests prove the pipeline, parsing,
guards and limits. Whether the live model follows the instructions is a separate, supervised live check.
"""
import json
import unittest
from unittest.mock import patch

from cyberbridge.ai.pilot import MAX_DEPLOYMENT_LIMIT, MAX_ESTIMATE_LIMIT, MODEL, Pilot, PilotSettings
from cyberbridge.platform import chat_service
from cyberbridge.platform.storage import Conflict
from test_vibe_security import SUSPICIOUS_EMAIL, Base, rid, say, tools

PROTECT = ("NEXT: Turn on 2-step verification for your shared business email today: open the account security settings and "
           "follow the 2-step verification steps.\n"
           "Your records show staff share one email login and no second sign-in step, so one stolen password opens everything.\n"
           "1. Turn it on for the shared email.\n2. Give each person their own login next.\n"
           "QUESTION: Which email service do you use?\nOPTIONS: Google Workspace | Microsoft 365 | Not sure")


class Structure(unittest.TestCase):
    def test_next_action_question_and_options_are_extracted(self):
        shaped = chat_service.structure(PROTECT)
        self.assertTrue(shaped["next_action"].startswith("Turn on 2-step verification"))
        self.assertTrue(shaped["text"].startswith("Turn on 2-step verification"), "the next action stays in the text for older clients")
        self.assertNotIn("OPTIONS", shaped["text"])
        self.assertNotIn("QUESTION", shaped["text"])
        self.assertEqual({"question": "Which email service do you use?", "options": ["Google Workspace", "Microsoft 365", "Not sure"]},
                         shaped["follow_up"])

    def test_plain_replies_and_bold_labels_still_work(self):
        self.assertEqual({"text": "Call the supplier on a known number.", "next_action": None, "follow_up": None},
                         chat_service.structure("Call the supplier on a known number."))
        shaped = chat_service.structure("**NEXT:** Pause the payment.\nOPTIONS: a | b | c | d | e")
        self.assertEqual(("Pause the payment.", ["a", "b", "c"]), (shaped["next_action"], shaped["follow_up"]["options"]))

    def test_inspection_claims_are_fabricated_actions(self):
        for text in ("I scanned your website and it looks fine.", "I have inspected the link.", "I visited the page.",
                     "I logged in to your account."):
            with self.subTest(text=text), self.assertRaises(chat_service.UnsafeReply) as caught:
                chat_service.safe_reply(text)
            self.assertEqual("action_claim", caught.exception.rule)
        self.assertEqual("You opened the link, so change the password.", chat_service.safe_reply("You opened the link, so change the password."))


class Conversations(Base):
    def test_general_protection_request_gets_one_next_action_and_options(self):
        token = self.guest()
        self.baseline_assessment(token, mfa="no")
        chat = self.conversation(token)
        self.script.replies += [tools(("get_business_context", {}), ("search_guides", {"codes": ["mfa"]})), say(PROTECT)]
        turn = self.turn(token, chat, "How do I protect my small shop from hackers?", consent=True)[1]
        self.assertEqual(("ai", {"passed": True}), (turn["mode"], turn["validation"]))
        self.assertTrue(turn["next_action"].startswith("Turn on 2-step verification"))
        self.assertEqual(["Google Workspace", "Microsoft 365", "Not sure"], turn["follow_up"]["options"])
        system = self.script.requests[0].system
        for phrase in ("What you cannot do", "scan or visit websites", "NEXT", "OPTIONS", "Respect what the user reported"):
            self.assertIn(phrase, system)

    def test_website_request_is_honest_about_capabilities(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [tools(("get_business_context", {})), say("I scanned your website and it looks secure.")]
        turn = self.turn(token, chat, "I want to check my website security", consent=True)[1]
        self.assertEqual(("rule_based", {"passed": False, "rule": "action_claim"}), (turn["mode"], turn["validation"]))
        text = turn["blocks"][0]["text"]
        self.assertIn("Direct website scanning is not available in this prototype, so nothing was inspected", text)
        self.assertIn("Secure", turn["next_action"])
        self.assertFalse(any(block.get("tool", "").startswith("check_") for block in turn["blocks"]))
        status = self.call("GET", "/api/guest/chat/status", token=token)[1]
        self.assertIn("Website scanning or visiting links", status["capabilities"]["unavailable"])
        self.assertEqual(["secure", "verify", "recover"], status["focus_options"])

    def test_malay_website_request_rule_based(self):
        token = self.guest()
        chat = self.conversation(token, "ms")
        turn = self.turn(token, chat, "Saya mahu semak keselamatan laman web saya", locale="ms")[1]
        self.assertIn("Imbasan laman web secara langsung tiada", turn["blocks"][0]["text"])
        self.assertIn("Buka Secure", turn["next_action"])

    def test_suspicious_link_is_checked_and_answered(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [tools(("search_guides", {"codes": ["unexpected_host"]})),
                                say("NEXT: Do not sign in through that link; open the service from your own bookmark.\n"
                                    "The structure check of a1 could not establish whether it is safe.")]
        turn = self.turn(token, chat, "Is this link safe? https://secure-login-update.xyz/verify", consent=True)[1]
        self.assertEqual("ai", turn["mode"], turn)
        self.assertEqual("required", self.tool_blocks(turn)["check_url"]["selected_by"])
        self.assertIn("bookmark", turn["next_action"])

    def test_unpaid_payment_change_never_becomes_a_financial_loss(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [tools(("triage_incident", {"exposures": ["credentials", "money"], "symptoms": []}),
                                      ("propose_incident", {"exposures": ["credentials", "money"], "symptoms": []})),
                                say("NEXT: Change the email password from a clean device.\nI have prepared an action for you to confirm.")]
        turn = self.turn(token, chat, "Supplier changed bank details and I typed our email password into their link. We have not paid yet.",
                         consent=True, artifacts=[SUSPICIOUS_EMAIL])[1]
        triage = self.tool_blocks(turn)["triage_incident"]["data"]
        self.assertEqual(["credentials"], triage["reported"]["exposures"])
        self.assertIn("payment", triage["reported"]["symptoms"])
        self.assertIn("user did not report that money was sent", triage["adjusted"][0])
        self.assertEqual(("account", "high"), (triage["category"], triage["urgency"]))
        card = turn["action_cards"][0]
        self.assertNotIn("money", card["prefill"]["exposures"])
        self.assertNotIn("997", " ".join(turn["emergency"]["steps"]), "no funds-moved emergency for an unpaid change")

    def test_reported_payment_keeps_the_financial_emergency(self):
        token = self.guest()
        chat = self.conversation(token)
        self.script.replies += [tools(("triage_incident", {"exposures": ["money"], "symptoms": ["payment"]})), say("NEXT: Call your bank now.")]
        turn = self.turn(token, chat, "We already paid RM5000 to the new supplier account", consent=True)[1]
        triage = self.tool_blocks(turn)["triage_incident"]["data"]
        self.assertEqual(("payment", "urgent"), (triage["category"], triage["urgency"]))
        self.assertNotIn("adjusted", triage)
        self.assertIn("997", " ".join(turn["emergency"]["steps"]))

    def test_follow_up_uses_earlier_context_and_focus(self):
        token = self.guest()
        status, created = self.call("POST", "/api/guest/chat/conversations", {"locale": "en", "focus": "verify"}, token)
        self.assertEqual((200, "verify"), (status, created["focus"]))
        self.assertEqual(400, self.call("POST", "/api/guest/chat/conversations", {"focus": "hack"}, token)[0])
        chat = created["conversation_id"]
        self.script.replies += [say("NEXT: Pause the payment.\nQUESTION: Did you already pay?\nOPTIONS: Yes | No")]
        first = self.turn(token, chat, "Supplier asked us to pay a new account", consent=True)[1]
        self.assertEqual("verify", first["focus"])
        self.assertIn("Conversation focus: Verify", self.script.requests[0].messages[-1]["content"][0]["text"])
        self.script.replies += [say("NEXT: Keep the payment paused and call the supplier on a known number.")]
        self.turn(token, chat, "No", consent=True)
        history = json.dumps(self.script.requests[1].messages)
        self.assertIn("Supplier asked us to pay a new account", history)
        self.assertIn("Pause the payment.", history)

    def test_shared_ledger_contention_falls_back_safely(self):
        token = self.guest()
        chat = self.conversation(token)
        with patch.object(Pilot, "invoke_converse", side_effect=Conflict("busy")):
            turn = self.turn(token, chat, "We shared a password", consent=True)
        self.assertEqual(200, turn[0])
        self.assertEqual(("rule_based", "ledger_busy"), (turn[1]["mode"], turn[1]["reason"]))
        self.assertTrue(turn[1]["emergency"]["urgent"])


class FocusedConversations(Base):
    chat_ai = False

    def start(self, token, focus=None):
        status, body = self.call("POST", "/api/guest/chat/conversations", {"locale": "en", **({"focus": focus} if focus else {})}, token)
        self.assertEqual(200, status, body)
        return body

    def test_each_mode_keeps_its_own_conversation_and_shares_records(self):
        token = self.guest()
        chats = {}
        for focus in (None, "secure", "verify", "recover"):
            chats[focus or "general"] = self.start(token, focus)["conversation_id"]
            self.turn(token, chats[focus or "general"], "hello")
        current = self.call("GET", "/api/guest/chat/conversations", token=token)[1]
        self.assertEqual({"general", "secure", "verify", "recover"}, set(current["by_focus"]))
        self.assertEqual(chats["verify"], current["by_focus"]["verify"]["conversation_id"])
        # A new Secure conversation replaces only the previous Secure one; other modes keep their history.
        fresh = self.start(token, "secure")
        self.assertEqual([chats["secure"]], fresh["replaced"])
        after = self.call("GET", "/api/guest/chat/conversations", token=token)[1]["by_focus"]
        self.assertEqual(fresh["conversation_id"], after["secure"]["conversation_id"])
        self.assertEqual(chats["recover"], after["recover"]["conversation_id"])
        self.assertEqual(1, len(after["recover"]["turns"]))
        # Business records are shared across modes: an incident saved in Recover is visible from Secure.
        recover = self.turn(token, chats["recover"], "Someone stole my business email password")[1]
        card = recover["action_cards"][0]["card_id"]
        self.assertEqual(200, self.confirm(token, chats["recover"], card)[0])
        secure = self.turn(token, fresh["conversation_id"], "What should I fix first?")[1]
        context = self.tool_blocks(secure)["get_business_context"]["data"]
        self.assertEqual(1, len(context["incidents"]))

    def test_focus_specific_starting_points(self):
        token = self.guest()
        expected = {"secure": ("Start with the short Secure check", "Help me protect my business accounts"),
                    "verify": ("Add the suspicious message, link or supplier invoice details", "Check a suspicious message"),
                    "recover": ("Tell me in one or two sentences what happened", "Someone stole my password")}
        for focus, (text, option) in expected.items():
            with self.subTest(focus=focus):
                chat = self.start(token, focus)["conversation_id"]
                turn = self.turn(token, chat, "hi there")[1]
                self.assertIn(text, turn["blocks"][0]["text"])
                self.assertIn(option, turn["follow_up"]["options"])
                self.assertEqual(focus, turn["focus"])
        malay = self.start(token, "recover")["conversation_id"]
        turn = self.turn(token, malay, "helo", locale="ms")[1]
        self.assertIn("Seseorang mencuri kata laluan saya", turn["follow_up"]["options"])

    def test_new_user_without_knowledge_gets_a_starting_point(self):
        token = self.guest()
        chat = self.start(token)["conversation_id"]
        turn = self.turn(token, chat, "I want to protect my business, but I don't know anything about cybersecurity.")[1]
        self.assertIn("Start with the short Secure check", turn["blocks"][0]["text"])
        self.assertIn("Open Secure and answer the short questions", turn["next_action"])
        self.assertTrue(turn["follow_up"]["options"])


class NoWorkspaceCap(Base):
    per_workspace = 0
    requests = 4

    def test_no_per_workspace_cap_but_the_global_cap_still_holds(self):
        token = self.guest()
        chat = self.conversation(token)
        for _ in range(3):
            self.script.replies += [say("NEXT: Pause the payment.")]
            self.turn(token, chat, "hello", consent=True)
        self.assertEqual(3, len(self.script.requests), "one workspace can use more than the old 3-call allowance")
        self.script.replies += [tools(("get_business_context", {}))]
        turn = self.turn(token, chat, "We shared a password", consent=True)[1]
        self.assertEqual(("rule_based", "limit_reached"), (turn["mode"], turn["reason"]))
        self.assertEqual(4, len(self.script.requests))
        status = self.call("GET", "/api/guest/chat/status", token=token)[1]["ai"]
        self.assertEqual((False, 0), (status["available"], status["allowance"]["attempts_remaining"]))
        self.assertNotIn("workspace_limit", status["allowance"])


class Budget(unittest.TestCase):
    def test_new_ceilings_and_reservation_arithmetic(self):
        self.assertEqual((400, 5_000_000), (MAX_DEPLOYMENT_LIMIT, MAX_ESTIMATE_LIMIT))
        settings = PilotSettings(model=MODEL, max_output=512, requests=400, budget=5_000_000, per_workspace=0)
        from cyberbridge.ai.converse import CONVERSE_INPUT_RESERVE
        from cyberbridge.ai.providers import Usage
        per_call = settings.estimate(Usage(CONVERSE_INPUT_RESERVE, settings.max_output))
        self.assertEqual(10_752, per_call)
        already = 6_656 + 7 * 10_752  # the production ledger before this change (8 attempts)
        self.assertEqual(457, (settings.budget - already) // per_call, "the budget would allow 457 more calls")
        self.assertLess(400 - 8, 457, "so the 400-call cap binds first: 392 more calls")
        for bad in ({"requests": 401}, {"budget": 5_000_001}, {"per_workspace": 401}):
            with self.subTest(bad=bad), self.assertRaises(Exception):
                PilotSettings(model=MODEL, max_output=512, **({"requests": 400, "budget": 5_000_000} | bad))


if __name__ == "__main__":
    unittest.main()
