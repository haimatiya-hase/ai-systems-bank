from bootstrap import sql, base, token as oauth, requests, storage
from app import token
from semantic import cube, report
from domain import *
from model import league
from charts import Board
import time, sys, psycopg, os
from decimal import Decimal


def save(name, obj):
    Path("proof/" + name + ".json").write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, default=str)
    )


def flink():
    url = "http://127.0.0.1:18081/jobs"
    job = next(
        j["id"]
        for j in requests.get(url).json()["jobs"]
        if j["status"] == "RUNNING"
        and j["id"] == Path(".private/job.log").read_text().strip().split()[-1]
    )
    return dict(
        job=job,
        checkpoints=requests.get(url + "/" + job + "/checkpoints").json()["counts"],
    )


def snapshots():
    h = oauth(Path(".private/reader").read_text())
    return {
        n: requests.get(
            base + "catalog/v1/bank3/namespaces/bank/tables/" + n, headers=h
        )
        .json()["metadata"]
        .get("current-snapshot-id")
        for n in ["audit", "service_log", "allocation", "assessments"]
    }


def count(n):
    sql("refresh table lake.bank." + n)
    return sql("select count(*) n from lake.bank." + n)[0]["n"]


def batch(name, items, table, n):
    start = time.monotonic()
    before = snapshots()
    offsets = publish(items)
    save(name + "_offsets", offsets)
    for i in range(60):
        time.sleep(2)
        after = snapshots()
        if after["audit"] == before["audit"]:
            continue
        if count(table) >= n:
            break
    else:
        raise TimeoutError(name)
    result = dict(
        name=name,
        before=before,
        after=after,
        count=count(table),
        table=table,
        seconds=time.monotonic() - start,
        **flink(),
    )
    save(name, result)
    print(result, flush=True)
    assert result["count"] == n


def sql_cube():
    with psycopg.connect(
        host="127.0.0.1",
        port=15432,
        user="superset",
        dbname="cube",
        password=os.environ["SQL_KEY"],
        sslmode="disable",
        autocommit=True,
        prepare_threshold=None,
    ) as conn:
        conn.execute("SET cube_cache = 'no-cache'")
        data = conn.execute(
            'SELECT "team_id", MEASURE("league_score") FROM public."TeamLeague" GROUP BY 1'
        ).fetchall()
        try:
            conn.execute('SELECT "customer_id" FROM public."Customers"').fetchall()
        except psycopg.Error as e:
            denied = str(e)[:130]
        else:
            raise AssertionError("Customers exposed")
        return dict(data), denied


def capture(name, expected):
    t = time.monotonic()
    for table in ["service_log", "assessments", "audit"]:
        count(table)
    src = sql(league)
    d = time.monotonic()
    authoritative = {x["team_id"]: float(x["league_score"]) for x in src}
    assert authoritative == dict(zip(TEAMS, expected)), authoritative
    refresh_attempts = []
    for attempt in range(10):
        resp = cube("load", token("league"), report("league"))["data"]
        c = time.monotonic()
        scores = {
            x["TeamLeague.team_id"]: float(x["TeamLeague.league_score"]) for x in resp
        }
        refresh_attempts.append(scores)
        if scores == authoritative:
            pg, denied = sql_cube()
            dashboard = Board().read()
            chart_scores = {
                x["team_id"]: float(x["league_score"])
                for x in dashboard["League standings"]
            }
            if chart_scores == scores == {k: float(v) for k, v in pg.items()}:
                break
        time.sleep(3)
    else:
        raise RuntimeError(f"Consumer refresh lag: {refresh_attempts}")
    end = time.monotonic()
    save(
        name,
        dict(
            **flink(),
            snapshot=snapshots(),
            expected=expected,
            refresh_attempts=refresh_attempts,
            source=src,
            rest=resp,
            sql=pg,
            sql_private_denied=denied,
            charts=dashboard,
            timings=dict(doris=d - t, cube=c - d, sql_and_charts=end - c),
            services=sql(
                "select count(distinct get_json_string(payload,'$.service_id')) n from lake.bank.service_log"
            ),
        ),
    )
    print(name, scores)


def first():
    assert count("service_log") == 1
    save(
        "single",
        dict(
            **flink(),
            snapshot=snapshots(),
            doris=sql("select * from lake.bank.service_log"),
            objects=[
                x["Key"] for x in storage().list_objects_v2(Bucket="bank3")["Contents"]
            ],
        ),
    )
    h, e = groups(1)
    batch("one_services", h[1:], "service_log", 120)
    batch("one_grades", e, "assessments", 30)
    capture("round1", [47.5, 42.5, 47.5, 0])


def second():
    h, e = groups(2)
    batch("two_services", h, "service_log", 200)
    batch("two_grades", e, "assessments", 50)
    capture("round2", [95, 92.5, 47.5, 0])


if __name__ == "__main__":
    {"first": first, "second": second}[sys.argv[1]]()
