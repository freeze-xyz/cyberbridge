"""Version 1 of the Secure self-assessment rules."""

from dataclasses import dataclass

from ..core.models import Severity

ANSWERS = ("yes", "no", "unsure")
QUESTIONNAIRE_VERSION = 1


@dataclass(frozen=True, slots=True)
class Question:
    key: str
    title: str
    prompt: str
    priority: Severity
    action: str


QUESTIONS = (
    Question("mfa", "Multi-factor authentication", "Do staff use a second sign-in step on important accounts?",
             Severity.HIGH, "Enable MFA on email and administrator accounts first"),
    Question("shared_accounts", "Individual staff accounts", "Does each employee have their own sign-in for work systems?",
             Severity.HIGH, "Replace shared staff sign-ins with named accounts"),
    Question("backups", "Backup readiness", "Do you back up important files and test that you can restore them?",
             Severity.HIGH, "Test restoring one important file from a recent backup"),
    Question("access", "Employee access", "Do you review access and remove it when staff leave or change roles?",
             Severity.MEDIUM, "Review staff permissions and remove access that is no longer needed"),
    Question("customer_data", "Customer information", "Do you limit who can see customer information and review what you keep?",
             Severity.MEDIUM, "List where customer data is stored and restrict access to staff who need it"),
)
