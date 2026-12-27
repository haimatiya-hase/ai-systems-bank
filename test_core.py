from exchange import *
import pytest, copy
from app import identity
from model import league


def test_pack():
    assert len(CASES) == 20 and all(
        sum(x["round"] == w for x in CASES.values()) == 10 for w in (1, 2)
    )
    for t in TEAMS:
        a = [allocation(t, c) for c in CASES]
        assert (
            len({x["representative_id"] for x in a})
            == len({x["customer_id"] for x in a})
            == 4
        )


def test_identity():
    with pytest.raises(PermissionError):
        identity("not_a_user")
    for c in CASES:
        for e in service("T01", c):
            authorize(e["representative_id"], e)
        ev = evaluation("T01", c)
        authorize("judge", ev)
        with pytest.raises(PermissionError):
            authorize(ev["representative_id"], dict(ev, actor=ev["representative_id"]))
        with pytest.raises(PermissionError):
            authorize("judge", dict(ev, branch_id="999"))


def test_contract():
    db = sqlite3.connect(":memory:")
    h = "a" * 40
    data = export("T01", sum(groups(1), []), h)
    assert len(data) == 20 and data[10]["service"] == None
    registry = set(map(digest, data))
    assert receive(db, data, "T01", h, registry) == 20
    assert receive(db, data, "T01", h, registry) == 0
    for mutation in [
        dict(team_id="T02"),
        dict(score=100),
        dict(case_id="CASE-02"),
        dict(result_version=0),
        dict(evaluations=[dict(data[0]["evaluations"][0], approver="R1011")]),
    ]:
        bad = copy.deepcopy(data)
        bad[0].update(mutation)
        import jsonschema

        with pytest.raises((ValueError, jsonschema.ValidationError)):
            receive(db, bad, "T01", h, registry | {digest(bad[0])})


def test_sql():
    # Execute the production SQL over an in-memory fixture in addition to the live Doris run.
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.create_function("get_json_string", 2, lambda raw, key: json.loads(raw)[key[2:]])
    db.execute("attach ':memory:' as bank")
    for table in ["service_log", "assessments", "allocation"]:
        db.execute("create table bank." + table + "(payload text)")

    def insert(table, items):
        db.executemany(
            "insert into bank." + table + " values(?)",
            [(json.dumps(x),) for x in items],
        )

    insert("allocation", [allocation(t, c) for t in TEAMS for c in CASES])
    from model import scored

    def run(q):
        return list(map(dict, db.execute(q.replace("lake.bank.", "bank."))))

    def scores():
        return {x["team_id"]: x for x in run(league)}

    def close(c, v=4, ratio=1, status="closed"):
        insert(
            "service_log",
            [
                dict(
                    service("T01", c)[-1],
                    event_version=v,
                    delay_ms=int(
                        CASES[c]["first_response_target_minutes"] * 60000 * ratio
                    ),
                    closure=v,
                    status=status,
                )
            ],
        )

    def grade(c, v=1, status="approved", closure=4, rating=5, quality=7):
        insert(
            "assessments",
            [
                dict(
                    evaluation("T01", c, v, status, closure),
                    rating=rating,
                    q_units=quality,
                    d_units=8,
                )
            ],
        )

    c = "CASE-01"
    close(c)
    grade(c, rating=4)
    assert run(scored)[0]["points"] == 88.75
    grade(c, 2, "draft")
    assert run(scored)[0]["points"] == 88.75
    grade(c, 3)
    assert run(scored)[0]["points"] == 95
    grade(c, 4, "revoked")
    assert run(scored) == []
    grade(c, 5)
    close(c, 5, status="in_progress")
    assert run(scored) == []
    close(c, 7)
    assert run(scored) == []
    grade(c, 6, closure=7)
    for i in range(2, 11):
        case = f"CASE-{i:02}"
        close(case)
        grade(case)
    assert (
        scores()["T01"]["league_score"] == 47.5
        and scores()["T01"]["completion_rate"] == 0.5
        and scores()["T04"]["league_score"] == 0
    )
    for i, r, expected in [(11, 1, 100), (12, 1.5, 50), (13, 1.51, 0)]:
        case = f"CASE-{i:02}"
        close(case, ratio=r)
        grade(case)
        assert next(x["sla"] for x in run(scored) if x["case_id"] == case) == expected


def test_producer_rejects_unrecognized_score_and_incomplete_event():
    import jsonschema

    event = service("T01", "CASE-01")[0]
    for broken in (
        dict(event, score=100),
        dict(event, occurred_at="invalid"),
        dict(event, event_version=0),
    ):
        with pytest.raises(jsonschema.ValidationError):
            authorize("R1011", broken)


def test_external_off_by_default(monkeypatch):
    from app import chat, QUESTIONS, asyncio

    monkeypatch.delenv("ENABLE_OPENAI", raising=False)
    with pytest.raises(PermissionError, match="External inference disabled"):
        asyncio.run(chat("M101", QUESTIONS[0], "openai"))
    monkeypatch.setenv("ENABLE_OPENAI", "1")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(PermissionError, match="External inference disabled"):
        asyncio.run(chat("M101", QUESTIONS[0], "openai"))
