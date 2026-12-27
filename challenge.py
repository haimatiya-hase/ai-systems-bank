"""Adversarial demo events and a real worker restart. Run once after round two."""

from live import *
from model import scored
import subprocess


def exercise():
    t, c = "T01", "CASE-01"
    a = service(t, c)[0]
    inputs = [
        a,
        dict(a, event_id="second", service_id="other"),
        dict(a, event_id="late"),
        dict(a, event_id="wrong", representative_id="R2021"),
        dict(a, note="conflicting"),
        {"team_id": t},
    ]
    save("invalid_inputs", inputs)
    if not Path("proof/unchanged.json").exists():
        batch("invalid", inputs, "audit", 256)
        errors = sql("select reason,count(*) n from lake.bank.audit group by reason")
        save("invalid_results", errors)
        assert {x["reason"] for x in errors} >= {
            "duplicate",
            "second_service",
            "old_or_gap",
            "mismatch_representative_id",
            "id_conflict",
        }
        capture("unchanged", [95, 92.5, 47.5, 0])

    def change(kind, v, m, status):
        return record(
            t,
            c,
            kind,
            v,
            m,
            status=status,
            actor="R1011",
            note="Synthetic demonstration " + kind,
        )

    def assess(name, event, table, n, expected):
        if Path("proof/" + name + "_check.json").exists():
            return
        if Path("proof/" + name + "_offsets.json").exists() and count(table) == n:
            save(
                name,
                dict(
                    name=name,
                    after=snapshots(),
                    count=n,
                    table=table,
                    resumed=True,
                    **flink(),
                ),
            )
        else:
            batch(name, [event], table, n)
        for tab in ["service_log", "assessments"]:
            count(tab)
        row = sql(
            "select points,closure,evaluation_version from ("
            + scored
            + ") tmp where service_id='T01-S01'"
        )
        save(name + "_check", dict(input=event, expected=expected, actual=row))
        assert ([float(x["points"]) for x in row]) == expected

    assess("note", change("note", 5, 100, "closed"), "service_log", 201, [95])
    assess("draft", evaluation(t, c, 2, "draft", perfect=True), "assessments", 51, [95])
    assess("correction", evaluation(t, c, 3, perfect=True), "assessments", 52, [100])
    assess("revocation", evaluation(t, c, 4, "revoked"), "assessments", 53, [])
    assess("restore", evaluation(t, c, 5), "assessments", 54, [95])
    assess("reopen", change("reopened", 6, 110, "in_progress"), "service_log", 202, [])
    assess("resolve", change("resolved", 7, 112, "resolved"), "service_log", 203, [])
    assess("reclose", change("closed", 8, 115, "closed"), "service_log", 204, [])
    grade = evaluation(t, c, 6, closure=8, perfect=True)
    grade["occurred_at"] = grade["ingested_at"] = "2026-12-15T10:00:00+00:00"
    assess("new_closure", grade, "assessments", 55, [100])
    capture("final", [95.25, 92.5, 47.5, 0])
    restart()


def restart():
    previous = flink()
    subprocess.run(["docker", "compose", "restart", "taskmanager"], check=True)
    for _ in range(120):
        time.sleep(2)
        try:
            current = flink()
            if current["checkpoints"]["restored"] > previous["checkpoints"]["restored"]:
                break
        except StopIteration:
            pass
    else:
        raise TimeoutError("No checkpoint recovery")
    save("recovery", dict(previous=previous, after=current))
    batch("replay", [service("T01", "CASE-01")[0]], "audit", 266)
    capture("recovered", [95.25, 92.5, 47.5, 0])
    items = []
    for table in ["service_log", "assessments"]:
        items.extend(
            json.loads(r["payload"])
            for r in sql("select payload from lake.bank." + table)
        )
    assert len(items) == len({x["event_id"] for x in items}) == 259
    Path("proof/events.jsonl").write_text(
        "".join(
            json.dumps(x, ensure_ascii=False) + "\n"
            for x in sorted(items, key=lambda x: x["event_id"])
        )
    )


if __name__ == "__main__":
    exercise()
