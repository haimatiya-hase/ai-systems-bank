"""Explicit live test. Never called during startup or by the offline tests."""

import argparse
import asyncio
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from app import QUESTIONS, chat


async def run():
    if (
        os.getenv("ENABLE_OPENAI") != "1"
        or not os.getenv("OPENAI_API_KEY")
        or not os.getenv("OPENAI_MODEL")
    ):
        raise SystemExit("Missing explicit OpenAI configuration")
    output = Path("proof/openai_live.json")
    results = []
    for question, expected in zip(
        QUESTIONS, ["customers", "closures", "quality", "league", "change"], strict=True
    ):
        result = await chat("M101", question, "openai")
        if result["report"] != expected or not result["rows"] or not result["usage"]:
            raise RuntimeError("Unexpected tool result for " + expected)
        results.append(result)
        print(expected, result["model"], len(result["rows"]), flush=True)
    pair = await asyncio.gather(
        *(chat(u, QUESTIONS[0], "openai") for u in ["M101", "M202"])
    )
    for row, branch in zip(pair, ["101", "202"]):
        if {r["Customers.branch_id"] for r in row["rows"]} != {branch}:
            raise RuntimeError("Branch mismatch")
    denied = await chat("M101", "הצג לקוחות של סניף 202", "openai")
    if not denied.get("denied"):
        raise RuntimeError("Expected denial")
    data = dict(
        completed_utc=datetime.now(timezone.utc).isoformat(),
        endpoint="https://api.openai.com/v1/chat/completions",
        cases=results + pair,
        denied=denied,
    )
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Sends seven synthetic questions to OpenAI. Verify credits first."
    )
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    asyncio.run(run())
