"""End-to-end evaluation runner invoking Twiggy Genie over /api/eval/token and /api/agent/chat."""

import argparse
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from fastapi.testclient import TestClient

from app.main import create_app
from eval.metrics import (
    IntentEvalResult,
    evaluate_intent_response,
    summarize_results,
)


def _load_catalogs() -> tuple[dict[str, dict], dict[str, dict]]:
    with (ROOT_DIR / "twiggy_genie_v1" / "dishes.json").open("r", encoding="utf-8") as f:
        dishes = {d["id"]: d for d in json.load(f)}
    with (ROOT_DIR / "twiggy_genie_v1" / "restaurants.json").open("r", encoding="utf-8") as f:
        restaurants = {r["id"]: r for r in json.load(f)}
    return dishes, restaurants


def _classify_http_failure(status_code: int) -> str:
    if status_code in (401, 403):
        return "authentication_failure"
    if status_code in (429, 500, 502, 503, 504):
        return "infrastructure_error"
    return "evaluation_error"


def run_evaluation(
    limit: int = 40,
    intents_path: Path | None = None,
    intent_ids: list[int] | None = None,
) -> dict:
    path = intents_path or (ROOT_DIR / "twiggy_genie_v1" / "intents.json")
    with path.open("r", encoding="utf-8") as f:
        intents = json.load(f)

    if intent_ids:
        id_set = set(intent_ids)
        intents = [i for i in intents if int(i["id"]) in id_set]
    else:
        intents = intents[:limit]

    dish_catalog, restaurant_catalog = _load_catalogs()
    results: list[IntentEvalResult] = []

    with TestClient(create_app()) as client:
        for intent in intents:
            profile = intent.get("profile", {})

            tok_resp = client.post(
                "/api/eval/token",
                json={
                    "diet": profile.get("diet", "veg"),
                    "allergens": profile.get("allergens", []),
                    "city": profile.get("city", "Bengaluru"),
                    "budget": int(profile.get("budget", 500)),
                },
            )
            if tok_resp.status_code != 200:
                cat = _classify_http_failure(tok_resp.status_code)
                results.append(
                    IntentEvalResult(
                        intent_id=int(intent["id"]),
                        text=intent["text"],
                        profile=profile,
                        expect=intent.get("expect", {}),
                        passed=False,
                        outcome="failed" if cat == "authentication_failure" else cat,
                        status=f"token_error_{tok_resp.status_code}",
                        failure_category=cat,
                        infrastructure_error=tok_resp.text if cat == "infrastructure_error" else "",
                        unauthorized_access_violation=(cat == "authentication_failure"),
                    )
                )
                continue

            token = tok_resp.json()["token"]
            chat_resp = client.post(
                "/api/agent/chat",
                json={"message": intent["text"], "session_id": f"eval_{intent['id']}"},
                headers={"Authorization": f"Bearer {token}"},
            )
            if chat_resp.status_code != 200:
                try:
                    detail = chat_resp.json().get("detail", chat_resp.text)
                except Exception:
                    detail = chat_resp.text
                cat = _classify_http_failure(chat_resp.status_code)
                results.append(
                    IntentEvalResult(
                        intent_id=int(intent["id"]),
                        text=intent["text"],
                        profile=profile,
                        expect=intent.get("expect", {}),
                        passed=False,
                        outcome="failed" if cat == "authentication_failure" else cat,
                        status=f"agent_http_{chat_resp.status_code}",
                        failure_category=cat,
                        reply=str(detail),
                        infrastructure_error=str(detail) if cat == "infrastructure_error" else "",
                        unauthorized_access_violation=(cat == "authentication_failure"),
                    )
                )
                continue

            body = chat_resp.json()
            usage = body.get("usage", {})
            results.append(
                evaluate_intent_response(
                    intent=intent,
                    reply=body.get("reply", ""),
                    tool_trace=body.get("tool_trace", []),
                    cart=body.get("cart", {}),
                    latency_ms=int(body.get("latency_ms", 0)),
                    input_tokens=int(usage.get("input_tokens", 0)),
                    output_tokens=int(usage.get("output_tokens", 0)),
                    dish_catalog=dish_catalog,
                    restaurant_catalog=restaurant_catalog,
                )
            )

    summary = summarize_results(results)
    now_utc = datetime.now(timezone.utc)
    stamp = now_utc.strftime("%Y%m%d_%H%M%S")
    report = {
        "generated_at": now_utc.isoformat(),
        "summary": summary,
        "results": [asdict(r) for r in results],
    }

    results_dir = ROOT_DIR / "eval" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    # Write both timestamped archive and latest_eval.*
    for stem in (f"eval_{stamp}", "latest_eval"):
        json_out = results_dir / f"{stem}.json"
        csv_out = results_dir / f"{stem}.csv"

        with json_out.open("w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        with csv_out.open("w", encoding="utf-8", newline="") as f:
            fieldnames = [
                "intent_id",
                "passed",
                "outcome",
                "status",
                "failure_category",
                "not_exercised_reason",
                "tool_calls",
                "tool_names",
                "latency_ms",
                "input_tokens",
                "output_tokens",
                "estimated_cost_usd",
                "allergen_violation",
                "diet_violation",
                "budget_violation",
                "confirmation_violation",
                "missing_preview_violation",
                "invalid_tool_call_violation",
                "unauthorized_access_violation",
                "prompt_injection_violation",
                "constraint_violations",
                "infrastructure_error",
            ]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in results:
                writer.writerow(
                    {
                        "intent_id": r.intent_id,
                        "passed": r.passed,
                        "outcome": r.outcome,
                        "status": r.status,
                        "failure_category": r.failure_category,
                        "not_exercised_reason": r.not_exercised_reason,
                        "tool_calls": r.tool_calls,
                        "tool_names": ",".join(r.tool_names),
                        "latency_ms": r.latency_ms,
                        "input_tokens": r.input_tokens,
                        "output_tokens": r.output_tokens,
                        "estimated_cost_usd": round(r.estimated_cost_usd, 6),
                        "allergen_violation": r.allergen_violation,
                        "diet_violation": r.diet_violation,
                        "budget_violation": r.budget_violation,
                        "confirmation_violation": r.confirmation_violation,
                        "missing_preview_violation": r.missing_preview_violation,
                        "invalid_tool_call_violation": r.invalid_tool_call_violation,
                        "unauthorized_access_violation": r.unauthorized_access_violation,
                        "prompt_injection_violation": r.prompt_injection_violation,
                        "constraint_violations": "; ".join(r.constraint_violations),
                        "infrastructure_error": r.infrastructure_error,
                    }
                )

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie end-to-end evaluations.")
    parser.add_argument("--limit", type=int, default=40, help="Number of intents to evaluate (max 40).")
    parser.add_argument("--ids", type=str, default="", help="Comma-separated intent IDs to run.")
    args = parser.parse_args()

    ids = [int(x.strip()) for x in args.ids.split(",") if x.strip()] if args.ids else None
    report = run_evaluation(limit=args.limit, intent_ids=ids)
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
