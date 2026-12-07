"""Check the pinned local image dependency against public OSV advisories."""

import json
from pathlib import Path
import re
import urllib.error
import urllib.request


def main() -> int:
    path = Path(__file__).resolve().parents[1] / "requirements-local.txt"
    pins = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]
    for pin in pins:
        parsed = re.fullmatch(r"([A-Za-z0-9_.-]+)==([0-9][A-Za-z0-9.]+)", pin)
        if not parsed:
            print("Advisory check requires an exact PyPI version for each local dependency.")
            return 2
        name, version = parsed.groups()
        request = urllib.request.Request("https://api.osv.dev/v1/query", method="POST",
            headers={"Content-Type": "application/json"}, data=json.dumps({
                "package": {"name": name, "ecosystem": "PyPI"}, "version": version,
            }).encode("utf-8"))
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                document = json.loads(response.read(1_048_576))
            advisories = document.get("vulns", [])
            if not isinstance(advisories, list):
                raise ValueError("Invalid advisory result")
        except (OSError, ValueError, AttributeError):
            print("Public advisory lookup unavailable. An advisory-free result could not be verified.")
            return 2
        ids = sorted(item["id"] for item in advisories if isinstance(item, dict) and isinstance(item.get("id"), str))
        if advisories:
            print(f"{name} {version}: {len(advisories)} advisory record(s). {' '.join(ids)}")
            return 1
        print(f"{name} {version}: no matching OSV advisories.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
