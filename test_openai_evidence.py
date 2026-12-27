"""Offline verification of the optional hosted demonstration against Cube."""

import json
from pathlib import Path
import pytest
from app import QUESTIONS


def read(name):
    return json.loads(Path(f"proof/{name}.json").read_text())


@pytest.mark.skipif(
    not Path("proof/openai_live.json").exists(),
    reason="Optional hosted capture not supplied",
)
def test_openai_evidence():
    evidence = read("openai_live")
    cases = evidence["cases"]
    assert len(cases) == 7 and evidence["denied"]["denied"]
    assert [c["question"] for c in cases[:5]] == QUESTIONS
    assert [c["report"] for c in cases[:5]] == [
        "customers",
        "closures",
        "quality",
        "league",
        "change",
    ]
    for case in cases:
        assert case["provider"] == "openai" and case["usage"]["total_tokens"] > 0
        assert case["calls"][-1] == ["query_tray", {"report_name": case["report"]}]

    def normalize(rows):
        return sorted(json.dumps(row, sort_keys=True) for row in rows)

    for case in cases[:3]:
        assert normalize(case["rows"]) == normalize(
            read("view_" + case["report"])["result"]
        )
    assert normalize(cases[3]["rows"]) == normalize(read("restricted")["rest"])
    assert {
        r["TeamLeague.team_id"]: float(r["TeamLeague.round_two_gain"])
        for r in cases[4]["rows"]
    } == {"T01": 47.5, "T02": 50, "T03": 0, "T04": 0}
    for branch, case in zip(["101", "202"], cases[-2:]):
        assert case["identity"]["branch_id"] == branch
        assert {r["Customers.branch_id"] for r in case["rows"]} == {branch}
    ui = read("openai_ui")
    assert ui["route"] == "/ask" and ui["result"]["provider"] == "openai"
    assert normalize(ui["result"]["rows"]) == normalize(cases[3]["rows"])
