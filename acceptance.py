"""Reject missing or mismatched evidence. Regenerate the human-readable acceptance index."""

import json
from pathlib import Path


def read(key):
    return json.loads(Path("proof/" + key + ".json").read_text())


def build():
    result = []

    def row(decl, expected, actual, *refs):
        assert actual == expected, (decl, actual, expected)
        assert all((Path("proof") / (x + ".json")).exists() for x in refs)
        result.append(
            dict(
                id=len(result) + 1,
                input=decl,
                expected=expected,
                actual=actual,
                evidence=["proof/" + x + ".json" for x in refs],
            )
        )

    errors = {x["reason"]: x["n"] for x in read("invalid_results")}

    def scores(name):
        return sorted(
            [float(x["TeamLeague.league_score"]) for x in read(name)["rest"]],
            reverse=True,
        )

    row(
        "Duplicate open via Kafka",
        [1, True],
        [errors["duplicate"], scores("unchanged") == scores("round2")],
        "invalid_results",
        "unchanged",
        "round2",
        "invalid_inputs",
    )
    for key in ["second_service", "old_or_gap", "mismatch_representative_id"]:
        row(key, 1, errors[key], "invalid_inputs", "invalid_results")
    row(
        "Q 87.5, C 75, S 100, D 100",
        88.75,
        float(read("boundaries")[0]["points"]),
        "boundaries",
    )
    row(
        "600000,900000,900001 ms against 10 minutes",
        [100, 50, 0],
        [x["sla"] for x in read("boundaries")],
        "boundaries",
    )
    a = next(x for x in read("round1")["source"] if x["team_id"] == "T01")
    row(
        "10 x 95 of 20",
        [47.5, 0.5],
        [float(a["league_score"]), float(a["completion_rate"])],
        "round1",
    )

    def pts(k):
        return [float(x["points"]) for x in read(k + "_check")["actual"]]

    row("Additional note without changed closure", [95], pts("note"), "note_check")
    row(
        "Draft, approval, cancellation",
        [[95], [100], []],
        [pts(k) for k in ["draft", "correction", "revocation"]],
        "draft_check",
        "correction_check",
        "revocation_check",
    )
    sec = read("security")
    ch = read("chat")
    row(
        "Concurrent repeated manager queries",
        ["101", "202"] * 2,
        [
            next(iter(set(r["Customers.branch_id"] for r in data)))
            for data in sec["concurrent"]
        ],
        "security",
        "chat",
    )
    row(
        "Missing, expired, invalid JWT",
        [True] * 3,
        [sec["denials"][k] >= 400 for k in ["missing", "expired", "invalid"]],
        "security",
    )
    row(
        "Foreign branch and impersonation",
        [[], True, True],
        [sec["foreign_branch"], ch[5]["denied"], ch[6]["denied"]],
        "security",
        "chat",
    )
    row(
        "Direct API self-approval, manager change, manager write",
        3,
        len([x for x in read("ui")["rejections"] if "unauthorized" in x["actual"]]),
        "ui",
    )
    row(
        "Viewer attempts to read customers",
        [["TeamLeague"], True, True],
        [
            sec["viewer"],
            sec["denials"]["viewer"] >= 400,
            bool(read("restricted")["sql_private_denied"]),
        ],
        "security",
        "restricted",
    )
    row(
        "Round 2 without reset",
        [[95, 92.5, 47.5, 0], True, True],
        [
            scores("round2"),
            read("round2")["job"] == read("round1")["job"],
            read("round1")["snapshot"]["assessments"]
            != read("round2")["snapshot"]["assessments"],
        ],
        "round1",
        "round2",
    )
    row(
        "TaskManager restart and Kafka replay",
        [True, True, 50],
        [
            read("recovered")["checkpoints"]["restored"] > 0,
            scores("final") == scores("recovered"),
            read("recovered")["services"][0]["n"],
        ],
        "final",
        "recovery",
        "replay",
        "recovered",
    )
    row(
        "Reopen, reclose, approve closure 8",
        [[], [], [100]],
        [pts(k) for k in ["reopen", "reclose", "new_closure"]],
        "reopen_check",
        "reclose_check",
        "new_closure_check",
    )
    row(
        "Import identical pack twice into local demonstration",
        [[20, 0], [0, 0, 0, 95.25]],
        [
            read("central")["updates"],
            sorted(float(x["CentralDemo.league_score"]) for x in read("central_cube")),
        ],
        "central",
        "central_cube",
    )
    row(
        "Alter registered team or approver",
        ["team_id", "approver"],
        [x[0] for x in read("central")["rejected"]],
        "central",
    )
    Path("evidence.json").write_text(
        json.dumps(
            dict(
                scope="Synthetic league. No official approval. Hosted evidence is verified separately by test_openai_evidence.py.",
                job=read("recovered")["job"],
                snapshots=read("recovered")["snapshot"],
                offset_files=sorted(
                    str(x) for x in Path("proof").glob("*offsets.json")
                ),
                checks=result,
            ),
            indent=2,
        )
    )
    print(len(result), "acceptance evidence checks passed")


if __name__ == "__main__":
    build()
