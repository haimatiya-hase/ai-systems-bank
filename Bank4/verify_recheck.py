"""Validate the independent verification capture offline, without API credentials."""

import json
from pathlib import Path

root = Path(__file__).resolve().parent / "output"


def read(name):
    return json.loads((root / "recheck" / (name + ".json")).read_text())


assert (root / "recheck/pytest.log").read_text().count(" PASSED") == 27
assert read("billing")["verified"] == 90
assert len(read("retrieval")) == 12 and all(x["passed"] for x in read("retrieval"))
assert len(read("graph")) == 7 and read("graph")[-1]["cross_branch"] == "blocked"
assert read("ui_smoke")["decisions_written"] == 0
for lang in ("ui_sandbox", "ui_en_sandbox"):
    ui = read(lang)
    assert "No human approvals" in ui["disclosure"]
    assert [x["actual"] for x in ui["cases"]] == [
        "CHANGE_SCHEDULED",
        "CUSTOMER_DECLINED",
    ]
assert [x["bill"]["plan_id"] for x in read("period_check")["periods"]] == [
    "PAYG",
    "TRANSFER8",
    "PAYG",
]
scores = {
    r["customer_id"]: r["score"]
    for r in json.loads((root / "predictions.json").read_text())
}
assert len(scores) == 10
assert {r["customer_id"]: r["score"] for r in read("predictions")} == scores
assert read("evidence")["decisions"] == "AUTOMATED TEST ONLY"
flink = read("flink")
assert flink["actual"] == flink["expected"]
assert (
    sum(flink["actual"].values())
    == flink["kafka"]["distinct"]
    == flink["kafka"]["duplicates"]
    == 599
)
cases = read("comparison")
assert len(cases) == len({r["session"] for r in cases}) == 18
assert {(r["case"], r["configuration"]) for r in cases} == {
    (n, c) for n in range(1, 7) for c in "ABC"
}
assert len({r["model"] for r in cases}) == 1
assert all(
    r["state"] == r["expected"]
    and r["source_present"]
    and r["tool_calls"] <= r["budget"]
    for r in cases
)
misses = [
    (r["customer"], r["configuration"], r["decision"], r["expected"])
    for r in cases
    if r["decision"] != r["expected"]
]
assert misses == [("C007", "A", "LOW_RISK", "CONTACT_BLOCKED")], misses
print(
    "Verified 27 regression results, 90 bills, 12 retrieval cases, 10 scores, both UIs, Kafka/Flink and 18 ADK runs."
)
print("Model classification differences:", misses)
