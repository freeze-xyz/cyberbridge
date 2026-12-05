"""Adaptive questionnaire rules and deterministic remediation guidance."""

from collections.abc import Mapping
from dataclasses import dataclass

from ..core.context import BusinessContext
from ..core.models import AssetKind, BusinessProfile, DigitalAsset, Finding, Provenance, Severity
from ..core.modules import ModuleResult, ModuleStatus, Parameter
from ..core.validation import identifier

ANSWERS = ("yes", "no", "unsure", "not_applicable")
VERSION = 2
GOOGLE_MFA = "https://knowledge.workspace.google.com/admin/security/deploy-2-step-verification"
MICROSOFT_MFA = "https://learn.microsoft.com/en-us/microsoft-365/admin/security-and-compliance/set-up-multi-factor-authentication"
GOOGLE_SHARING = "https://knowledge.workspace.google.com/admin/drive/manage-external-sharing-for-your-organization"
MICROSOFT_SHARING = "https://learn.microsoft.com/en-us/sharepoint/turn-external-sharing-on-or-off"


@dataclass(frozen=True, slots=True)
class Rule:
    key: str
    title: str
    prompt: str
    asset_kinds: tuple[AssetKind, ...]
    outside_scope_without_asset: bool
    why: str
    action: str
    steps: tuple[str, ...]
    confirm: str
    effort: str = "Short setup or team review"
    depends_on: tuple[str, ...] = ()
    time_sensitive: bool = False


RULES = (
    Rule("mfa", "Multi-factor authentication", "Do staff use a second sign-in step on important work accounts?",
         (AssetKind.EMAIL_SERVICE, AssetKind.CLOUD_ACCOUNT), False,
         "A stolen password could let someone read mail or impersonate your business.",
         "Enable a second sign-in step for work accounts",
         ("Identify the person who administers your email or account platform.",
          "Enable multi-factor authentication for administrators first, then help individual staff enrol."),
         "Check the list of enrolled users and try a sign-in with a test account. Never share recovery codes.",
         depends_on=("shared_accounts",), time_sensitive=True),
    Rule("shared_accounts", "Individual employee accounts", "Does each employee have their own sign-in for work systems?",
         (AssetKind.EMAIL_SERVICE, AssetKind.APPLICATION), False,
         "Shared sign-ins make it harder to remove a former employee and tell who changed a setting.",
         "Replace shared sign-ins with named accounts",
         ("List shared sign-ins without writing down passwords.", "Set up named accounts and grant only the access each employee needs."),
         "Check that staff can sign in individually and shared sign-ins are disabled where possible.", time_sensitive=True),
    Rule("access", "Employee access", "Do you review access and remove it promptly when people leave or change roles?",
         (AssetKind.CLOUD_ACCOUNT, AssetKind.APPLICATION), False,
         "Access left behind can expose business files or let former accounts change them.",
         "Review who can access work systems",
         ("Ask each tool owner for the current access list.", "Remove unneeded access and agree who updates the list when staff leave."),
         "Compare the platform access list with the current staff roster.", depends_on=("shared_accounts",)),
    Rule("customer_data", "Customer information", "Is customer information kept only where needed and restricted to staff who need it?",
         (AssetKind.CLOUD_ACCOUNT, AssetKind.APPLICATION), False,
         "Unneeded copies and broad access make accidental disclosure harder to control.",
         "Limit who can see customer information",
         ("Record which systems contain customer data without copying the data.", "Review access and agree which records should be retained."),
         "Use a test account to confirm a person outside the authorized group cannot open a test record."),
    Rule("cloud_sharing", "Cloud sharing", "Do you review external links and limit sharing to the intended people?",
         (AssetKind.CLOUD_ACCOUNT,), True,
         "An unrestricted link can be forwarded outside your business.", "Review external and public sharing links",
         ("Review external sharing settings with your cloud administrator.", "Replace public links with access for named recipients where practical."),
         "Try opening a non-sensitive test file as a signed-out visitor and as an intended recipient.",
         depends_on=("access",)),
    Rule("backups", "Backup readiness", "Do you back up important business data and test that you can restore it?",
         (AssetKind.CLOUD_ACCOUNT, AssetKind.DEVICE, AssetKind.APPLICATION), False,
         "A backup that has never been restored may not help after a deletion or outage.",
         "Test restoring a non-sensitive file from backup",
         ("Choose one non-sensitive test file from a business-critical system.",
          "Restore a copy to a separate location and note the date and result."),
         "Open the restored file and record who to contact if the restore fails.",
         effort="A scheduled restore exercise", time_sensitive=True),
    Rule("website", "Website protection", "Do you keep your website software current and review who can administer it?",
         (AssetKind.WEBSITE, AssetKind.DOMAIN), True,
         "Outdated website software and unneeded administrator accounts can interrupt sales or change what customers see.",
         "Review website updates and administrator access",
         ("Ask your hosting provider who manages updates and backups.", "Review administrator accounts and schedule updates using the provider’s process."),
         "Check the provider’s update and access screens after the work. Test the normal customer journey."),
    Rule("updates", "Software updates", "Do your team’s devices and business apps receive supported security updates?",
         (AssetKind.DEVICE, AssetKind.APPLICATION), False,
         "Unsupported or unpatched software can expose the files and accounts your team depends on.",
         "Review security update settings",
         ("Identify devices or apps without an update owner.", "Check that automatic updates are on where appropriate and plan replacements for unsupported software."),
         "Check the update status for a sample device and confirm that important applications still work."),
)
BY_KEY = {item.key: item for item in RULES}


def affected_asset(rule: Rule, assets: tuple[DigitalAsset, ...]) -> DigitalAsset | None:
    matches = [asset for asset in assets if asset.kind in rule.asset_kinds]
    return min(matches, key=lambda asset: (asset.importance != "essential", rule.asset_kinds.index(asset.kind), asset.record_id),
               default=None)


def applicable_rules(assets: tuple[DigitalAsset, ...], *, website: bool = False, cloud: bool = False) -> tuple[Rule, ...]:
    declared = {"website": website, "cloud_sharing": cloud}
    return tuple(rule for rule in RULES if not rule.outside_scope_without_asset or declared.get(rule.key)
                 or affected_asset(rule, assets))


def priority(rule: Rule, asset: DigitalAsset | None, profile: BusinessProfile) -> tuple[Severity, str]:
    if asset and asset.importance == "essential" and rule.time_sensitive:
        return Severity.HIGH, "An essential system is affected and the reported gap needs prompt attention."
    if rule.key == "customer_data" and profile.sector == "Healthcare and wellness":
        return Severity.HIGH, "The business works in healthcare or wellness, where customer information can be particularly sensitive."
    if asset and asset.importance == "essential":
        return Severity.MEDIUM, "The affected system is essential. Schedule a change with its owner to avoid interrupting work."
    return Severity.MEDIUM, "The business reported a gap. Confirm who owns the setting and plan a change."


def remediation(rule: Rule, onboarding: dict) -> dict:
    steps = list(rule.steps)
    references = []
    if rule.key == "mfa":
        if onboarding.get("email") == "Google Workspace":
            steps.append("In Google Admin, review Security, Authentication and 2-Step Verification for the relevant staff group.")
            references.append({"label": "Google Workspace 2-Step Verification", "url": GOOGLE_MFA})
        if onboarding.get("email") == "Microsoft 365":
            steps.append("Ask the Microsoft 365 administrator to review Entra security defaults or Conditional Access for your plan.")
            references.append({"label": "Microsoft 365 multifactor authentication", "url": MICROSOFT_MFA})
    if rule.key == "cloud_sharing":
        if onboarding.get("cloud") == "Google Drive":
            steps.append("In Google Admin, open Google Workspace, Drive and Docs, then Sharing settings.")
            references.append({"label": "Google Drive external sharing", "url": GOOGLE_SHARING})
        if onboarding.get("cloud") == "OneDrive / SharePoint":
            steps.append("In the SharePoint admin center, review the organization and site sharing policies.")
            references.append({"label": "SharePoint external sharing", "url": MICROSOFT_SHARING})
    return {"steps": steps, "confirm": rule.confirm, "effort": rule.effort,
            "cost": "Start with your current plan. Ask your provider about fees before changing plans.",
            "dependencies": [BY_KEY[key].title for key in rule.depends_on], "references": references}


def run(context: BusinessContext, parameters: Mapping[str, Parameter]) -> ModuleResult:
    if any(type(parameters.get(key)) is not bool for key in ("profile_website", "profile_cloud")):
        raise ValueError("The business platform context is unavailable")
    rules = applicable_rules(context.assets, website=parameters["profile_website"] is True,
                             cloud=parameters["profile_cloud"] is True)
    if set(parameters) != {"assessment_mode", "assessment_id", "profile_website", "profile_cloud", *(rule.key for rule in rules)}:
        raise ValueError("Reload the questionnaire to match your current asset registry")
    assessment_id = parameters["assessment_id"]
    identifier(assessment_id, "assessment ID")
    findings = []
    for rule in rules:
        answer = parameters[rule.key]
        if answer not in ANSWERS:
            raise ValueError("Choose one response for each topic")
        if answer != "no":
            continue
        asset = affected_asset(rule, context.assets)
        severity, _ = priority(rule, asset, context.profile)
        findings.append(Finding(context.scope.business_id, f"adv-{rule.key}", "secure",
                                f"The business reported a gap in {rule.title.lower()}.", severity,
                                Provenance.SELF_REPORTED, assessment_id, asset.record_id if asset else None))
    return ModuleResult(ModuleStatus.COMPLETED, tuple(findings))
