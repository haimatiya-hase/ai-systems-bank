"""Synthetic league. A stable service, representative and case allocation per round."""

from pathlib import Path
from datetime import datetime, timedelta, timezone
import json

PACK = json.loads(Path("cases.json").read_text())
CASES = {x["case_id"]: x for x in PACK["cases"]}
TEAMS = ["T01", "T02", "T03", "T04"]


def allocation(t, c):
    x = CASES[c]
    b = {"A": "101", "B": "202"}[x["branch_slot"]]
    slot = str(x["customer_slot"])
    return dict(
        team_id=t,
        case_id=c,
        branch_id=b,
        manager_id="M" + b,
        representative_id="R" + b + slot,
        customer_id=t + "C" + b + slot,
        service_type=x["service_type"],
        priority=x["priority"],
        target=x["first_response_target_minutes"],
        wave=x["round"],
    )


def record(t, c, kind, v, minutes, **extra):
    a = allocation(t, c)
    sid = t + "-S" + c[-2:]
    dt = datetime(2026, 12, 15, 8, tzinfo=timezone.utc) + timedelta(
        days=a["wave"] - 1, minutes=minutes
    )
    return dict(
        a,
        schema_version=1,
        service_id=sid,
        event_id=f"{sid}-{kind}-{v}",
        event_type=kind,
        event_version=v,
        occurred_at=dt.isoformat(),
        ingested_at=(dt + timedelta(seconds=1)).isoformat(),
        channel="chat",
        **extra,
    )


def service(t, c):
    a = allocation(t, c)
    delay = a["target"] * (1 if t != "T02" or a["wave"] == 2 else 1.5)
    return [
        record(
            t,
            c,
            k,
            i,
            m,
            status=s,
            actor=a["representative_id"],
            note=CASES[c]["title_he"] if i == 1 else "Synthetic demonstration · " + k,
        )
        for i, (k, m, s) in enumerate(
            [
                ("service_opened", 0, "open"),
                ("first_response", delay, "in_progress"),
                ("resolved", delay + 1, "resolved"),
                ("closed", delay + 2, "closed"),
            ],
            1,
        )
    ]


def evaluation(t, c, v=1, status="approved", closure=4, perfect=False):
    return record(
        t,
        c,
        "evaluation",
        v,
        90 + v,
        status=status,
        actor="judge",
        evaluation_id=t + "-E" + c[-2:],
        evaluation_version=v,
        closure=closure,
        q=["complete"] * 3
        + [
            "complete"
            if perfect or (t == "T02" and CASES[c]["round"] == 2)
            else "partial"
        ],
        d=["complete"] * 4,
        rating=5,
        note="Synthetic rubric: all documentation present. Q4 reflects clarity.",
        approver="judge" if status != "draft" else None,
    )


def groups(w):
    pairs = [
        (t, c)
        for t in TEAMS[:3]
        for c, x in CASES.items()
        if x["round"] == w and (t != "T03" or w == 1)
    ]
    return [e for pair in pairs for e in service(*pair)], [
        evaluation(*pair) for pair in pairs
    ]


# Server-owned case allocation. Only the synthetic T01 reviewer is enrolled.
REVIEW_CASES = {("T01", "judge"): tuple(sorted(CASES))}


def can_review(user, team, case):
    return case in REVIEW_CASES.get((team, user), ())


def authorize(user, e):
    import jsonschema

    jsonschema.validate(
        e,
        json.loads(Path("event.schema.json").read_text()),
        format_checker=jsonschema.FormatChecker(),
    )
    a = allocation("T01", e["case_id"])
    if any(e.get(k) != v for k, v in a.items()) or e["actor"] != user:
        raise PermissionError("Assignment mismatch")
    if e["event_type"] == "evaluation":
        if not can_review(user, e["team_id"], e["case_id"]) or e.get("approver") != (
            "judge" if e["status"] != "draft" else None
        ):
            raise PermissionError("Judge required")
    elif user != a["representative_id"]:
        raise PermissionError("Assigned representative required")


def publish(events):
    from confluent_kafka import Producer

    p = Producer({"bootstrap.servers": "127.0.0.1:39092", "enable.idempotence": True})
    offsets = []

    def callback(err, msg):
        if not err:
            offsets.append(
                [msg.topic(), msg.partition(), msg.offset(), msg.key().decode()]
            )

    for e in events:
        p.produce(
            "evaluations" if e.get("event_type") == "evaluation" else "services",
            key=e.get("team_id", "") + ":" + e.get("service_id", ""),
            value=json.dumps(e, ensure_ascii=False, sort_keys=True),
            on_delivery=callback,
        )
    if p.flush(30) or len(offsets) != len(events):
        raise RuntimeError("Incomplete Kafka delivery")
    return offsets
