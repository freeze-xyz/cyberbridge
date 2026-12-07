"""Bilingual, approved defensive advice and a closed specialist response vocabulary."""

import json
import re

from .providers import Advice, AdviceRequest

ROUTES = ("secure", "verify", "recover")
LOCALES = ("en", "ms")
NAMES = {"secure": "Secure", "verify": "Verify", "recover": "Recover"}
LINKS = {"secure": "secure-findings", "verify": "verify", "recover": "recover"}
INSTRUCTIONS = {
    "secure": "Select practical control improvements and a reassessment step for the synthetic control gap.",
    "verify": "Select independent checks and ways to pause an unverified request. Do not determine authenticity.",
    "recover": "Prioritize account containment and preservation. An incident is user reported. Do not claim recovery.",
}
STEPS = {
    "secure": {
        "mfa": ("Ask your administrator to enable a second sign-in step for key accounts.",
                "Minta pentadbir mengaktifkan pengesahan dua langkah bagi akaun penting."),
        "restore_test": ("Test restoring a non-sensitive file before relying on a backup.",
                         "Uji pemulihan fail yang tidak sensitif sebelum bergantung pada sandaran."),
        "reassess": ("Run the Secure questionnaire again after your team checks the setting.",
                     "Jalankan semula penilaian Secure selepas pasukan anda menyemak tetapan."),
        "inventory": ("Confirm who owns the affected service and record the asset before making changes.",
                      "Sahkan pemilik perkhidmatan dan rekodkan aset sebelum membuat perubahan."),
        "google": ("In Google Workspace, ask the admin to review 2-Step Verification for staff accounts.",
                   "Dalam Google Workspace, minta pentadbir menyemak Pengesahan 2 Langkah untuk akaun kakitangan."),
        "microsoft": ("In Microsoft 365, ask the admin to review MFA coverage for staff accounts.",
                      "Dalam Microsoft 365, minta pentadbir menyemak liputan MFA untuk akaun kakitangan."),
        "website": ("Confirm who can administer the website and schedule supported updates with your host.",
                    "Sahkan siapa yang boleh mentadbir laman web dan jadualkan kemas kini bersama penyedia hos."),
        "sharing": ("Review who has access to a shared folder. Restrict it to people who need it.",
                    "Semak siapa yang boleh mengakses folder kongsi. Hadkan akses kepada orang yang memerlukannya."),
    },
    "verify": {
        "pause": ("Pause the payment or reply while you check the request.",
                  "Tangguhkan bayaran atau balasan sementara anda menyemak permintaan itu."),
        "trusted_contact": ("Contact the supplier or sender using a number you already trust.",
                            "Hubungi pembekal atau pengirim menggunakan nombor yang sudah anda percayai."),
        "exposure": ("Open Recover only if your team reports that access, funds or information were exposed.",
                      "Buka Recover hanya jika pasukan melaporkan akses, wang atau maklumat terdedah."),
        "invoice": ("Compare changes against a previous trusted invoice and confirm payment details independently.",
                    "Bandingkan perubahan dengan invois terdahulu yang dipercayai dan sahkan butiran bayaran secara bebas."),
    },
    "recover": {
        "contact_admin": ("Contact your trusted administrator or provider from a safe device.",
                          "Hubungi pentadbir atau penyedia yang dipercayai menggunakan peranti yang selamat."),
        "preserve": ("Keep the original records and write down the times before making changes.",
                     "Simpan rekod asal dan catat masa kejadian sebelum membuat perubahan."),
        "checklist": ("Open the incident checklist and mark only work your team has completed.",
                      "Buka senarai semak insiden dan tandakan hanya kerja yang sudah diselesaikan."),
        "credentials": ("Ask your administrator to secure the affected account and revoke active sessions.",
                        "Minta pentadbir melindungi akaun yang terjejas dan membatalkan sesi yang masih aktif."),
        "payment": ("Use your bank’s official channel to report a suspected payment incident promptly.",
                    "Gunakan saluran rasmi bank anda untuk segera melaporkan insiden bayaran yang disyaki."),
        "follow_up": ("Review the earlier Secure findings once the urgent incident steps are complete.",
                      "Semak penemuan Secure terdahulu selepas langkah segera untuk insiden selesai."),
    },
}
SYNTHETIC = {
    "secure": ("Reported second sign-in step is disabled in a fictional business.", "self_reported"),
    "verify": ("The recorded training invoice comparison shows a changed payment field.", "observed"),
    "recover": ("A fictional business reported sharing sign-in details and recorded an open response task.", "self_reported"),
}
SYNTHETIC_LABELS = {
    "secure": ("Training example: the business reported that a second sign-in step was off.",
               "Contoh latihan: perniagaan melaporkan bahawa pengesahan dua langkah dimatikan."),
    "verify": ("Training example: the invoice comparison recorded a changed payment field.",
               "Contoh latihan: perbandingan invois menunjukkan medan bayaran berubah."),
    "recover": ("Training example: the business reported sharing sign-in details.",
                "Contoh latihan: perniagaan melaporkan butiran log masuk telah dikongsi."),
}
SYNTHETIC_CODES = {
    "secure": ("mfa", "reassess", "inventory"),
    "verify": ("pause", "trusted_contact", "invoice"),
    "recover": ("contact_admin", "credentials", "preserve", "checklist"),
}
_ROUTE_WORDS = {
    "recover": r"\b(recover|recovery|restore|incident|breach|ransomware|locked out|stolen|already paid|shared .*?(?:password|credentials)|credential exposure|pulih|pemulihan|insiden|terdedah|dicuri|terkunci|dikongsi)\b",
    "verify": r"\b(verify|suspicious|phishing|invoice|payment|supplier|message|email from|url|link|invois|bayaran|pembekal|mesej|pautan|penipuan|pancingan)\b",
    "secure": r"\b(secure|assessment|protect|password|mfa|backup|updates|website|security settings|screenshot|lindung|keselamatan|penilaian|sandaran|kata laluan|tetapan|tangkapan skrin)\b",
}


def translate(values: tuple[str, str], locale: str) -> str:
    return values[1] if locale == "ms" else values[0]


def route_question(question: str, focus: str, previous: str) -> str | None:
    if focus in ROUTES:
        return focus
    candidate = question.casefold()
    for route in ROUTES[::-1]:
        if re.search(_ROUTE_WORDS[route], candidate):
            return route
    if previous in ROUTES and re.search(
        r"\b(?:follow up|next step|do next|what now|what should i do|explain that|does this mean|"
        r"langkah seterusnya|selepas ini|terangkan itu|maksudnya)\b", candidate,
    ):
        return previous
    return None


def suggestions(route: str, codes: tuple[str, ...], locale: str) -> list[str]:
    return [translate(STEPS[route][code], locale) for code in codes]


def _unique(pairs: list) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate response field")
    return result


def _object(advice: Advice) -> dict:
    try:
        payload = json.loads(advice.text, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValueError("The advice is not a supported JSON object") from None
    if type(payload) is not dict:
        raise ValueError("The advice is not a supported JSON object")
    return payload


def prepare_synthetic(route: str, output_limit: int) -> AdviceRequest:
    fact, provenance = SYNTHETIC[route]
    frame = {"facts": [{"id": f"fixture-{route}", "text": fact, "provenance": provenance}],
             "advice_codes": {code: STEPS[route][code][0] for code in SYNTHETIC_CODES[route]},
             "output": {"recommendations": [{"code": "an advice_codes key", "evidence_id": f"fixture-{route}"}],
                        "uncertainty": "limited or insufficient"}}
    instruction = ("You select codes for a synthetic defensive training scenario. " + INSTRUCTIONS[route] +
                   " Return only a JSON object matching the envelope. Use one to three distinct advice codes, "
                   "each with the listed evidence ID. Do not add free text, source records or verification claims.")
    return AdviceRequest(json.dumps(frame, ensure_ascii=False, separators=(",", ":")), output_limit, instruction)


def validate_synthetic(route: str, response: Advice) -> tuple[tuple[str, ...], str]:
    body = _object(response)
    if set(body) != {"recommendations", "uncertainty"} or body["uncertainty"] not in ("limited", "insufficient"):
        raise ValueError("Unsupported specialist response")
    rows = body["recommendations"]
    if type(rows) is not list or not 1 <= len(rows) <= 3:
        raise ValueError("Unsupported recommendation count")
    codes = []
    for row in rows:
        if (type(row) is not dict or set(row) != {"code", "evidence_id"} or type(row["code"]) is not str
                or row["code"] not in SYNTHETIC_CODES[route] or row["evidence_id"] != f"fixture-{route}" or row["code"] in codes):
            raise ValueError("Unsupported or ungrounded recommendation")
        codes.append(row["code"])
    return tuple(codes), body["uncertainty"]
