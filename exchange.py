"""Offline demo registrar. Official data is never submitted by this code."""

import hashlib, json, subprocess, sqlite3, re
from domain import *


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def export(team, events, commit, version=1):
    assert re.fullmatch("[a-f0-9]{40}", commit)
    rows = []
    for c in CASES:
        items = [x for x in events if x["team_id"] == team and x["case_id"] == c]
        history = sorted(
            (x for x in items if x["event_type"] != "evaluation"),
            key=lambda x: x["event_version"],
        )
        ev = sorted(
            (x for x in items if x["event_type"] == "evaluation"),
            key=lambda x: x["evaluation_version"],
        )
        service = None
        if history:
            s = history[-1]
            service = {
                k: s[k]
                for k in [
                    "service_id",
                    "branch_id",
                    "customer_id",
                    "representative_id",
                    "event_version",
                    "status",
                ]
            }
            service.update(
                opened_at=history[0]["occurred_at"],
                first_response_at=next(
                    (
                        e["occurred_at"]
                        for e in history
                        if e["event_type"] == "first_response"
                    ),
                    None,
                ),
                closure=next(
                    (
                        e["event_version"]
                        for e in reversed(history)
                        if e["event_type"] == "closed"
                    ),
                    None,
                )
                if s["status"] == "closed"
                else None,
            )
        evaluations = [
            {
                k: e[k]
                for k in [
                    "evaluation_id",
                    "evaluation_version",
                    "actor",
                    "approver",
                    "q",
                    "d",
                    "rating",
                    "note",
                    "closure",
                    "status",
                ]
            }
            for e in ev
        ]
        rows.append(
            dict(
                schema_version=1,
                case_pack_id=PACK["case_pack_id"],
                team_id=team,
                case_id=c,
                result_version=version,
                submission_commit=commit,
                service=service,
                evaluations=evaluations,
                evidence_refs=["proof/events.jsonl#" + e["event_id"] for e in items],
            )
        )
    return rows


def receive(db, rows, team, commit, verified):
    # verified comes from the registrar's independent attestation of evidence, never from the submitted file.
    import jsonschema

    schema = json.loads(Path("result.schema.json").read_text())
    if len(rows) != 20 or {r["case_id"] for r in rows} != set(CASES):
        raise ValueError("case pack")
    db.execute(
        "create table if not exists entries(team text,c text,v integer,h text,primary key(team,c,v))"
    )
    changes = 0
    with db:
        for r in rows:
            jsonschema.validate(r, schema)
            if (
                r["team_id"] != team
                or r["submission_commit"] != commit
                or digest(r) not in verified
            ):
                raise ValueError("unverified result")
            c = r["case_id"]
            v = r["result_version"]
            s = r["service"]
            a = allocation(team, c)
            if not s and r["evaluations"]:
                raise ValueError("orphan")
            if s and any(
                s[k] != a[k] for k in ["customer_id", "branch_id", "representative_id"]
            ):
                raise ValueError("assignment")
            prev = 0
            for e in r["evaluations"]:
                if (
                    e["actor"] != "judge"
                    or e["approver"] != ("judge" if e["status"] != "draft" else None)
                    or e["evaluation_version"] <= prev
                ):
                    raise ValueError("authority/version")
                prev = e["evaluation_version"]
            last = db.execute(
                "select v,h from entries where team=? and c=? order by v desc limit 1",
                (team, c),
            ).fetchone()
            if last and (last[0] > v or last[0] == v and last[1] != digest(r)):
                raise ValueError("version conflict")
            changes += db.execute(
                "insert or ignore into entries values(?,?,?,?)", (team, c, v, digest(r))
            ).rowcount
    return changes


def schema():
    st = {"type": "string", "minLength": 1}
    n = {"type": "integer", "minimum": 1}

    def obj(**kw):
        return dict(
            type="object", additionalProperties=False, properties=kw, required=list(kw)
        )

    def arr(item):
        return dict(type="array", items=item)

    levels = dict(
        arr(dict(enum=["missing", "partial", "complete"])), minItems=4, maxItems=4
    )
    service = obj(
        service_id=st,
        branch_id=st,
        customer_id=st,
        representative_id=st,
        event_version=n,
        status=dict(enum=["open", "in_progress", "resolved", "closed"]),
        opened_at=st,
        first_response_at={"type": ["string", "null"]},
        closure={"type": ["integer", "null"]},
    )
    ev = obj(
        evaluation_id=st,
        evaluation_version=n,
        actor=st,
        approver={"type": ["string", "null"]},
        q=levels,
        d=levels,
        rating=dict(n, maximum=5),
        note=st,
        closure=n,
        status=dict(enum=["approved", "draft", "revoked"]),
    )
    result = obj(
        schema_version={"const": 1},
        case_pack_id={"const": PACK["case_pack_id"]},
        team_id=st,
        case_id=dict(enum=list(CASES)),
        result_version=n,
        submission_commit=dict(st, pattern="^[0-9a-f]{40}$"),
        service={"anyOf": [service, {"type": "null"}]},
        evaluations=arr(ev),
        evidence_refs=arr(st),
    )
    Path("result.schema.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    schema()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    events = [
        json.loads(l) for l in Path("proof/events.jsonl").read_text().splitlines()
    ]
    rows = export("T01", events, commit)
    Path("team_service_results.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
    )
