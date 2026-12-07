"""Run the approved UI using the loopback development server and its real API."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
os.environ["CB_LIVE_AI"] = "false"
os.environ["AWS_EC2_METADATA_DISABLED"] = "true"
sys.path.insert(0, str(ROOT / "backend"))

from cyberbridge import dev_server

if __name__ == "__main__":
    for name in ("workspace.js", "shared.js", "receptionist.js", "knowledge.js", "reports.js", "workspace.css"):
        media = "text/css" if name.endswith(".css") else "text/javascript"
        asset = f"integration/{name}"
        dev_server.STATIC[f"/{asset}"] = (asset, f"{media}; charset=utf-8")
    dev_server.main()
