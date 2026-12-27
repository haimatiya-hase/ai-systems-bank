"""Explicit authenticated read-only Gradio test against a live OpenAI server."""

import argparse
import json
import os
from pathlib import Path
from gradio_client import Client
from app import QUESTIONS


def check():
    users = dict(x.split("\t") for x in Path(".private/users").read_text().splitlines())
    client = Client(
        "http://127.0.0.1:" + os.getenv("BANK3_PORT", "7863") + "/",
        auth=("M101", users["M101"]),
        verbose=False,
    )
    catalog = client.predict("catalog", api_name="/ask")[1]
    assert "query_tray" in catalog["tools"] and "model" not in catalog
    text, data = client.predict(QUESTIONS[3], api_name="/ask")
    reference = json.loads(Path("proof/openai_live.json").read_text())["cases"][3]
    assert data["provider"] == "openai" and data["report"] == "league"
    assert data["identity"] == reference["identity"]
    assert data["rows"] == reference["rows"] and text == data["answer"]
    assert "95.250000" in text and data["usage"]["total_tokens"] > 0
    Path("proof/openai_ui.json").write_text(
        json.dumps(
            dict(route="/ask", catalog=catalog, result=data),
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    print(data["model"], data["usage"]["total_tokens"], "Gradio verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="One live question using the active Gradio server"
    )
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    check()
