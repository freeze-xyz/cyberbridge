"""Regression tests for Recover and receptionist classification: credential exposure, negation, mixed reports, Malay."""
import unittest

from cyberbridge.services import knowledge, receptionist, recover_playbooks as playbooks


def ask(message, locale="en"):
    return receptionist.triage(message, locale, None)


class CredentialExposure(unittest.TestCase):
    def test_reported_credential_exposure_is_an_urgent_account_case_not_ransomware(self):
        for message, locale in (("I shared my email password with a fake login page", "en"),
                                ("Our staff password was leaked", "en"),
                                ("I typed our email password into a link from the supplier", "en"),
                                ("Saya terkongsi kata laluan e-mel", "ms"),
                                ("Kami masukkan kata laluan di laman palsu", "ms"),
                                ("Kata laluan akaun bank kami bocor", "ms")):
            with self.subTest(message=message):
                result = ask(message, locale)
                self.assertEqual(("recover", True), (result["route"], result["urgent"]))
                self.assertIn("credentials", result["signals"])
                self.assertNotIn("encryption", result["signals"])
                self.assertIn("account-takeover", [item["id"] for item in result["articles"]])

    def test_account_guidance_tells_the_owner_what_to_do_now(self):
        steps = " ".join(ask("I typed our email password into a fake page")["emergency"])
        for phrase in ("clean device", "change the password", "same password", "sign out all active sessions", "second sign-in step"):
            self.assertIn(phrase, steps)
        malay = " ".join(ask("Saya terkongsi kata laluan e-mel", "ms")["emergency"])
        for phrase in ("tukar kata laluan", "log keluar semua sesi aktif", "langkah log masuk kedua"):
            self.assertIn(phrase, malay)
        self.assertEqual({rule["id"] for rule in playbooks.IMMEDIATE}, set(playbooks.IMMEDIATE_MS))

    def test_files_that_cannot_be_opened_are_not_ransomware_without_ransom_wording(self):
        mixed = ask("Our password leaked and we cannot open any files")
        self.assertEqual({"credentials", "files"}, set(mixed["signals"]))
        self.assertEqual(("account", "files"), playbooks.categories("guided", ["credentials", "files"], ["files_missing"]))
        self.assertNotIn("ransomware", [item["id"] for item in mixed["articles"]])
        real = ask("All our files are encrypted and there is a ransom note")
        self.assertIn("encryption", real["signals"])
        self.assertEqual("ransomware", playbooks.categories("guided", [], ["encryption"])[0])
        self.assertIn("ransomware", [item.id for item in knowledge.for_codes(["encryption"])])


class RecoverStarterPrompts(unittest.TestCase):
    def test_every_recover_starter_raises_its_emergency_signal(self):
        cases = {"Someone stole my password.": "credentials", "Someone stole my business email password": "credentials",
                 "I think I paid a scammer.": "money", "I cannot access my business files.": "files",
                 "Seseorang mencuri kata laluan saya.": "credentials", "Saya rasa saya telah membayar penipu.": "money",
                 "Saya tidak dapat mengakses fail perniagaan saya.": "files"}
        for message, signal in cases.items():
            with self.subTest(message=message):
                self.assertIn(signal, receptionist.screen(" ".join(message.split()).casefold())[0])

    def test_unpaid_and_negated_reports_stay_quiet(self):
        for message in ("We have not paid yet.", "We have not paid the scammer", "We did not share our password",
                        "Our supplier sent new payment instructions. We have not paid anything.",
                        "They sent payment details and a payment request by email"):
            with self.subTest(message=message):
                self.assertEqual([], receptionist.screen(message.casefold())[0])


class Negation(unittest.TestCase):
    def test_negated_signals_are_ignored(self):
        for message in ("We are not hacked, just asking about password managers", "We did not share our password",
                        "Kami tidak berkongsi kata laluan", "No one has logged in, how do we add 2FA?"):
            with self.subTest(message=message):
                result = ask(message)
                self.assertFalse(result["urgent"], result)
                self.assertNotEqual("recover", result["route"])

    def test_a_later_positive_clause_still_counts(self):
        result = ask("We were not hacked but someone logged in to our email")
        self.assertEqual(("recover", True), (result["route"], result["urgent"]))


class MixedReports(unittest.TestCase):
    def test_exposed_credentials_outrank_an_unpaid_payment_change(self):
        self.assertEqual(("account", "payment"), playbooks.categories("guided", ["credentials"], ["payment"]))

    def test_moved_money_and_ransomware_stay_first(self):
        self.assertEqual("payment", playbooks.categories("guided", ["credentials", "money"], [])[0])
        self.assertEqual("ransomware", playbooks.categories("guided", ["credentials"], ["encryption"])[0])
        self.assertEqual("data", playbooks.categories("guided", ["credentials", "data"], [])[0])

    def test_an_explicit_category_is_respected(self):
        self.assertEqual("payment", playbooks.categories("payment", ["credentials"], [])[0])

    def test_mixed_plan_keeps_account_containment(self):
        plan = playbooks.plan("account", ["credentials"], ["payment"], [], selected="guided")
        text = " ".join(plan["immediate"])
        self.assertIn("change the password", text)
        self.assertIn("Pause unverified payments", text)


if __name__ == "__main__":
    unittest.main()
