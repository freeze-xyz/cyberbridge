"""Run the offline Node checks of the production sign-in code from the standard test command."""
from pathlib import Path
import shutil
import subprocess
import unittest
CHECK = Path(__file__).with_name("frontend_beta_check.cjs")
class FrontendBetaTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the browser JavaScript checks")
    def test_pkce_token_handling_and_authenticated_app_flow(self):
        result = subprocess.run(["node", "--test", str(CHECK)], capture_output=True, text=True, timeout=120, check=False)
        self.assertEqual(0, result.returncode, result.stdout[-4000:] + result.stderr[-2000:])

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the browser JavaScript checks")
    def test_guest_access_without_sign_in(self):
        result = subprocess.run(["node", "--test", str(CHECK.with_name("frontend_guest_check.cjs"))], capture_output=True, text=True,
                                timeout=120, check=False)
        self.assertEqual(0, result.returncode, result.stdout[-4000:] + result.stderr[-2000:])
if __name__ == "__main__":
    unittest.main()
