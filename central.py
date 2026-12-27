"""Separate local importer, restricted to synthetic demonstrations only."""

from exchange import *
from snapshot import ingest
from bootstrap import sql
from model import league
import sys


def demo():
    rows = [
        json.loads(l)
        for l in Path("team_service_results.jsonl").read_text().splitlines()
    ]
    # Trust the locally registered Git revision and independent run artifact, not the file's own claims.
    commit = sys.argv[1]
    assert re.fullmatch("[a-f0-9]{40}", commit)
    verified_events = subprocess.check_output(
        ["git", "show", commit + ":proof/events.jsonl"], text=True
    )
    expected = export(
        "T01", [json.loads(l) for l in verified_events.splitlines()], commit
    )
    registry = {digest(x) for x in expected}
    db = sqlite3.connect(":memory:")
    updates = [receive(db, rows, "T01", commit, registry) for _ in range(2)]
    assert updates == [20, 0]
    failures = []
    for key in ["team_id", "approver"]:
        bad = json.loads(json.dumps(rows))
        if key == "team_id":
            bad[0][key] = "T02"
        else:
            bad[0]["evaluations"][0][key] = "R1011"
        try:
            receive(db, bad, "T01", commit, registry)
        except ValueError as e:
            failures.append([key, str(e)])
    assert len(failures) == 2
    data = []
    for t in TEAMS:
        for c in CASES:
            data.append(dict(allocation(t, c), event_id=t + "-" + c, kind="allocation"))
    for x in rows:
        s = x["service"]
        if not s:
            continue
        a = allocation(x["team_id"], x["case_id"])
        delay = (
            int(
                (
                    datetime.fromisoformat(s["first_response_at"])
                    - datetime.fromisoformat(s["opened_at"])
                ).total_seconds()
                * 1000
            )
            if s["first_response_at"]
            else -1
        )
        data.append(
            dict(
                a,
                **{
                    k: s[k]
                    for k in ["status", "event_version", "service_id", "closure"]
                },
                event_id=s["service_id"],
                kind="service_log",
                delay_ms=delay,
            )
        )
        for e in x["evaluations"]:

            def units(k):
                return sum(["missing", "partial", "complete"].index(l) for l in e[k])

            data.append(
                dict(
                    e,
                    event_id=e["evaluation_id"] + "-" + str(e["evaluation_version"]),
                    kind="assessments",
                    service_id=s["service_id"],
                    q_units=units("q"),
                    d_units=units("d"),
                )
            )
    receipt = ingest(data, "central")
    table = receipt["table"]
    sql(f"GRANT SELECT_PRIV ON lake.bank.{table} TO 'bankreader'@'%'")
    query = league
    for n in ["allocation", "service_log", "assessments"]:
        query = query.replace(
            "lake.bank." + n,
            f"(select payload from lake.bank.{table} where get_json_string(payload,'$.kind')='{n}') {n}_src",
        )
    source = sql(query)
    model = dict(
        public=False,
        sql=query,
        dimensions={"team_id": dict(sql="team_id", type="string")},
        measures={"league_score": dict(sql="league_score", type="max")},
    )
    Path("model/central.js").write_text(
        "cube('CentralData',"
        + json.dumps(model)
        + ");\nview('CentralDemo',{public:true,access_policy:[{group:'teacher',member_level:{includes:'*'},row_level:{allow_all:true}}],cubes:[{join_path:CentralData,includes:['team_id','league_score']}]});"
    )
    Path("proof/central.json").write_text(
        json.dumps(
            dict(
                demo_only=True,
                registered_commit=commit,
                updates=updates,
                rejected=failures,
                receipt=receipt,
                source=source,
            ),
            default=str,
            indent=2,
        )
    )
    print(receipt)


if __name__ == "__main__":
    demo()
