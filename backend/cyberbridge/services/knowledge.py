"""Code-owned cybersecurity knowledge library for Malaysian small businesses.

Articles are static, reviewed text in English and Bahasa Malaysia. They link to official sources only and map to the
codes the rest of CyberBridge uses (Secure topics, Verify indicator codes, Recover playbooks, website checks), so
specialists, the receptionist and reports can cite them. No article is generated at runtime.
"""
from dataclasses import dataclass
import re
from . import adaptive, recover_playbooks as playbooks

OFFICIAL = {
    "cyber999": ("Cyber999 incident reporting (CyberSecurity Malaysia)", playbooks.CYBER999),
    "nsrc": ("National Scam Response Centre 997", playbooks.NSRC),
    "jpdp": ("Personal Data Protection Commissioner reporting", playbooks.JPDP),
    "google_mfa": ("Google Workspace: deploy 2-Step Verification", adaptive.GOOGLE_MFA),
    "microsoft_mfa": ("Microsoft 365: set up multifactor authentication", adaptive.MICROSOFT_MFA),
    "google_sharing": ("Google Workspace: manage external sharing", adaptive.GOOGLE_SHARING),
    "microsoft_sharing": ("Microsoft SharePoint: external sharing", adaptive.MICROSOFT_SHARING),
}


@dataclass(frozen=True, slots=True)
class Article:
    id: str
    module: str
    title: tuple[str, str]
    summary: tuple[str, str]
    steps: tuple[str, ...]
    codes: tuple[str, ...]
    references: tuple[str, ...] = ()
    urgent: bool = False


ARTICLES = (
    Article("mfa-basics", "secure", ("Turn on a second sign-in step", "Aktifkan langkah log masuk kedua"),
            ("A second sign-in step stops most account takeovers that start with a stolen password.",
             "Langkah log masuk kedua menghalang kebanyakan pengambilalihan akaun yang bermula dengan kata laluan dicuri."),
            ("Start with email and admin accounts.", "Prefer an authenticator app or security key over SMS.",
             "Store backup codes somewhere safe and offline.", "Reassess in CyberBridge after setup."),
            ("mfa", "secrets", "credentials", "login", "account"), ("google_mfa", "microsoft_mfa")),
    Article("individual-accounts", "secure", ("Give each person their own account", "Berikan akaun sendiri kepada setiap orang"),
            ("Shared logins hide who did what and make it hard to remove access safely.",
             "Log masuk dikongsi menyukarkan jejak tindakan dan penarikan akses dengan selamat."),
            ("List shared logins.", "Create named accounts for each staff member.", "Retire the shared login after moving work."),
            ("shared_accounts", "access")),
    Article("access-review", "secure", ("Review and remove access promptly", "Semak dan tarik balik akses dengan segera"),
            ("Former staff and old suppliers with live access are a common entry point.",
             "Bekas kakitangan dan pembekal lama yang masih mempunyai akses ialah pintu masuk biasa."),
            ("Review admin and finance access monthly.", "Remove access the day someone leaves.", "Record who approved each change."),
            ("access", "shared_accounts", "admin")),
    Article("customer-data", "secure", ("Keep customer information to a minimum", "Simpan maklumat pelanggan seminimum mungkin"),
            ("Holding less personal data, in fewer places, reduces the harm of any leak.",
             "Menyimpan kurang data peribadi di lebih sedikit tempat mengurangkan kesan kebocoran."),
            ("Find where customer data is kept.", "Delete what you no longer need.", "Limit access to staff who need it."),
            ("customer_data", "data", "data_shared"), ("jpdp",)),
    Article("cloud-sharing", "secure", ("Check who your files are shared with", "Semak dengan siapa fail anda dikongsi"),
            ("Open 'anyone with the link' shares can expose files to people outside the business.",
             "Perkongsian 'sesiapa yang mempunyai pautan' boleh mendedahkan fail kepada orang luar."),
            ("Review externally shared folders.", "Switch to named people where possible.", "Set links to expire."),
            ("cloud_sharing", "data_shared"), ("google_sharing", "microsoft_sharing")),
    Article("backups", "secure", ("Back up and test a restore", "Buat sandaran dan uji pemulihan"),
            ("A backup only helps if you can restore it, and if ransomware cannot reach it.",
             "Sandaran hanya membantu jika boleh dipulihkan dan tidak boleh dicapai oleh perisian tebusan."),
            ("Keep at least one copy offline or separate.", "Test restoring one file each month.", "Write down who can restore."),
            ("backups", "backup", "files", "files_missing", "ransomware", "encryption")),
    Article("updates", "secure", ("Keep devices and apps updated", "Kemas kini peranti dan aplikasi"),
            ("Supported, updated software closes known weaknesses that attackers scan for.",
             "Perisian yang disokong dan dikemas kini menutup kelemahan yang diketahui."),
            ("Turn on automatic updates.", "Replace devices that no longer receive updates.", "Update website plugins and themes."),
            ("updates", "website", "visible_version_information")),
    Article("website-basics", "secure", ("Website security basics", "Asas keselamatan laman web"),
            ("HTTPS, security headers and careful cookie settings protect visitors and sign-ins.",
             "HTTPS, pengepala keselamatan dan tetapan kuki yang teliti melindungi pelawat dan log masuk."),
            ("Serve every page over HTTPS and redirect HTTP.", "Add HSTS, a Content-Security-Policy and nosniff.",
             "Mark session cookies Secure, HttpOnly and SameSite.", "Turn off debug output on the live site."),
            ("website", "https_response", "tls_certificate_validation", "tls_certificate_expiry", "tls_protocol", "http_to_https",
             "hsts", "content_security_policy", "frame_protection", "mime_type_protection", "referrer_policy", "cookie_attributes",
             "debug_or_diagnostic_headers", "internal_address_disclosure", "cross_origin_credential_policy")),
    Article("phishing-signs", "verify", ("Spotting a phishing message", "Mengenal pasti mesej pancingan data"),
            ("Pressure, a mismatched sender and requests for passwords or codes are warning signs, not proof.",
             "Tekanan, penghantar tidak sepadan dan permintaan kata laluan atau kod ialah tanda amaran, bukan bukti."),
            ("Do not reply, click or share codes.", "Contact the sender using details you already trust.", "Review it in Verify."),
            ("sender_mismatch", "sender_unknown", "identity_mismatch", "impersonation", "urgency", "pressure", "secrets",
             "embedded_credentials")),
    Article("suspicious-links", "verify", ("Checking a link before you open it", "Menyemak pautan sebelum membukanya"),
            ("Look-alike domains, numeric hosts and unusual ports often hide where a link really goes.",
             "Domain serupa, hos berangka dan port luar biasa sering menyembunyikan destinasi sebenar pautan."),
            ("Read the hostname from right to left.", "Type known addresses yourself.", "Never enter a password from a message link."),
            ("plain_http", "numeric_host", "unexpected_host", "long_host", "unusual_port", "misleading_label", "complex_path",
             "international_name", "unsupported_url")),
    Article("invoice-fraud", "verify", ("Changed bank details on an invoice", "Butiran bank berubah pada invois"),
            ("A request to pay a new account is the most common business payment fraud.",
             "Permintaan membayar ke akaun baharu ialah penipuan bayaran perniagaan yang paling biasa."),
            ("Pause the payment.", "Call the supplier on a number from an earlier invoice.", "Have a second person approve changes."),
            ("invoice_bank", "invoice_account", "invoice_instructions", "invoice_amount", "invoice_missing", "possible_duplicate", "payment"),
            ("nsrc",)),
    Article("account-takeover", "recover", ("If an account may be taken over", "Jika akaun mungkin diambil alih"),
            ("Act quickly from a clean device, end active sessions and add a second sign-in step.",
             "Bertindak segera dari peranti bersih, tamatkan sesi aktif dan tambah langkah log masuk kedua."),
            ("Use a clean device to contact your administrator.", "Reset the password and end other sessions.",
             "Check mail forwarding rules and recovery options.", "Turn on a second sign-in step, then reassess."),
            ("account", "credentials", "login", "locked_out", "mfa"), ("cyber999",), urgent=True),
    Article("payment-fraud", "recover", ("If money was sent to a scammer", "Jika wang dihantar kepada penipu"),
            ("Speed matters: banks can sometimes stop or trace a transfer if told immediately.",
             "Kepantasan penting: bank kadangkala boleh menghentikan atau menjejak pemindahan jika dimaklumkan segera."),
            ("Call your bank on its official number now.", "Call the National Scam Response Centre at 997.", "Keep all messages and receipts."),
            ("money", "payment"), ("nsrc", "cyber999"), urgent=True),
    Article("ransomware", "recover", ("If files are suddenly encrypted", "Jika fail tiba-tiba disulitkan"),
            ("Isolate affected devices, preserve evidence and get specialist help before restoring.",
             "Asingkan peranti terjejas, simpan bukti dan dapatkan bantuan pakar sebelum memulihkan."),
            ("Disconnect affected devices from the network where safe.", "Do not wipe or restart them.",
             "Contact a qualified responder.", "Restore only from a backup you know is clean."),
            ("ransomware", "encryption", "files", "files_missing"), ("cyber999",), urgent=True),
    Article("data-exposure", "recover", ("If personal data may be exposed", "Jika data peribadi mungkin terdedah"),
            ("Restrict access, preserve records and involve the person responsible for privacy promptly.",
             "Hadkan akses, simpan rekod dan libatkan pegawai privasi dengan segera."),
            ("Remove the exposed sharing or access.", "Record what was exposed and when.", "Assess whether notification is required."),
            ("data", "data_shared", "customer_data"), ("jpdp", "cyber999"), urgent=True),
    Article("website-compromise", "recover", ("If your website was changed", "Jika laman web anda diubah"),
            ("Contain the site with your host, keep evidence and restore from a known clean point.",
             "Kawal laman dengan hos anda, simpan bukti dan pulihkan dari titik bersih yang diketahui."),
            ("Ask your host to take the site offline or into maintenance.", "Change admin passwords from a clean device.",
             "Restore from a clean backup and update everything."), ("site_change", "website"), ("cyber999",)),
)
BY_ID = {article.id: article for article in ARTICLES}
MODULES = ("secure", "verify", "recover")
_WORD = re.compile(r"[a-z0-9]+")


def _text(values: tuple[str, str], locale: str) -> str:
    return values[1] if locale == "ms" else values[0]


def present(article: Article, locale: str = "en", *, full: bool = False) -> dict:
    item = {"id": article.id, "module": article.module, "title": _text(article.title, locale),
            "summary": _text(article.summary, locale), "urgent": article.urgent}
    if full:
        item |= {"steps": list(article.steps), "codes": list(article.codes),
                 "references": [{"label": OFFICIAL[key][0], "url": OFFICIAL[key][1]} for key in article.references]}
    return item


def for_codes(codes, limit: int = 3, *, urgent_first: bool = True) -> list[Article]:
    """Articles matching the most codes. Ties go to urgent articles first unless `urgent_first` is false."""
    wanted = set(codes)
    scored = [(-len(wanted & set(article.codes)), article.urgent != urgent_first, index, article)
              for index, article in enumerate(ARTICLES) if wanted & set(article.codes)]
    return [item[-1] for item in sorted(scored)[:limit]]


def search(query: str, locale: str = "en", module: str | None = None, limit: int = 5) -> list[Article]:
    words = set(_WORD.findall(query.casefold()))
    if not words:
        return []
    scored = []
    for index, article in enumerate(ARTICLES):
        if module and article.module != module:
            continue
        haystack = " ".join((*article.title, *article.summary, *article.steps, *article.codes)).casefold().replace("_", " ")
        terms = set(_WORD.findall(haystack))
        score = len(words & terms)
        if score:
            scored.append((-score, index, article))
    return [item[-1] for item in sorted(scored)[:limit]]
