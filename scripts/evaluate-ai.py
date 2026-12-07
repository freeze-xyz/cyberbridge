"""Offline evaluation of the receptionist and cross-service rules against the labelled fictional dataset.

Usage: python -B scripts/evaluate-ai.py [--json]. Exit code 1 if any threshold is missed. No network or model access.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from cyberbridge.ai import intelligence  # noqa: E402
from cyberbridge.services import receptionist  # noqa: E402


def evaluate(dataset: dict) -> dict:
    rows, failures = [], []
    for case in dataset["receptionist"]:
        result = receptionist.triage(case["message"], case.get("locale", "en"), None)
        articles = [item["id"] for item in result["articles"]]
        row = {"message": case["message"], "route_ok": result["route"] == case["route"], "urgent": result["urgent"],
               "expected_urgent": case["urgent"], "article_ok": case["article"] is None or case["article"] in articles,
               "known_limitation": case.get("known_limitation")}
        rows.append(row)
        if not (row["route_ok"] and row["article_ok"] and row["urgent"] == case["urgent"]):
            failures.append({"message": case["message"], "route": result["route"], "expected": case["route"],
                             "urgent": result["urgent"], "articles": articles, "known_limitation": case.get("known_limitation")})
    scored = [row for row in rows if not row["known_limitation"]]
    true_urgent = sum(row["urgent"] and row["expected_urgent"] for row in scored)
    predicted, actual = sum(row["urgent"] for row in scored), sum(row["expected_urgent"] for row in scored)
    with_article = [row for row, case in zip(rows, dataset["receptionist"]) if case["article"] and not row["known_limitation"]]
    exact = 0
    for case in dataset["connections"]:
        found = {module: {code: {"id": f"{module}-{code}", "kind": module, "source_provenance": "fixture", "priority": "high"}
                          for code in case[module]} for module in ("secure", "verify", "recover")}
        ids = sorted(item["id"] for item in intelligence.connections_from(found))
        if ids == sorted(case["expected"]):
            exact += 1
        else:
            failures.append({"connection_case": case["name"], "got": ids, "expected": case["expected"]})
    metrics = {
        "route_accuracy": round(sum(row["route_ok"] for row in scored) / len(scored), 3),
        "urgent_recall": round(true_urgent / actual, 3) if actual else 1.0,
        "urgent_precision": round(true_urgent / predicted, 3) if predicted else 1.0,
        "article_hit_rate": round(sum(row["article_ok"] for row in with_article) / len(with_article), 3),
        "connection_exact": round(exact / len(dataset["connections"]), 3),
        "cases": {"receptionist": len(scored), "known_limitations": len(rows) - len(scored), "connections": len(dataset["connections"])},
    }
    missed = [name for name, minimum in dataset["thresholds"].items() if metrics[name] < minimum]
    return {"metrics": metrics, "thresholds": dataset["thresholds"], "missed": missed, "failures": failures}


def main() -> int:
    dataset = json.loads((ROOT / "examples" / "phase10-ai-evaluation.json").read_text(encoding="utf-8"))
    report = evaluate(dataset)
    if "--json" in sys.argv:
        print(json.dumps(report, indent=2))
    else:
        for name, value in report["metrics"].items():
            print(f"{name}: {value}")
        for item in report["failures"]:
            print("FAIL", json.dumps(item))
        print("PASS" if not report["missed"] else f"MISSED: {', '.join(report['missed'])}")
    return 1 if report["missed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
