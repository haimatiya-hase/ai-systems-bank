from live import *
from security import check
from model import scored, valid


def verify():
    check()
    query = dict(
        dimensions=["CentralDemo.team_id"], measures=["CentralDemo.league_score"]
    )
    data = cube("load", token("teacher"), query)["data"]
    assert {
        x["CentralDemo.team_id"]: float(x["CentralDemo.league_score"]) for x in data
    } == dict(zip(TEAMS, [95.25, 0, 0, 0]))
    save("central_cube", data)
    # Reuse the very same component and weighting SQL with boundary inputs in Doris.
    parts = valid[valid.index("case when") : valid.index(" as sla")]
    fixture = " UNION ALL ".join(
        f"select {m} as delay_ms,10 as target" for m in (600000, 900000, 900001)
    )
    expr = scored[scored.index("cast(") : scored.index(" as points")]
    actual = sql(
        f"select delay_ms,sla,{expr} as points from (select delay_ms,87.5 as quality,75 as satisfaction,100 as documentation,{parts} as sla from ({fixture}) s) z order by delay_ms"
    )
    assert [x["sla"] for x in actual] == [100, 50, 0] and float(
        actual[0]["points"]
    ) == 88.75
    save("boundaries", actual)
    capture("restricted", [95.25, 92.5, 47.5, 0])
    for name in ("events", "representatives", "closures", "quality", "customers"):
        q = report(name)
        result = cube("load", token("M101"), q)["data"]
        assert result
        save("view_" + name, dict(query=q, result=result))
    q = report("customers")
    rep = cube("load", token("R1011"), q)["data"]
    assert len(rep) == 1 and rep[0]["Customers.representative_id"] == "R1011"
    save("rep", rep)
    print("Verified live views, scope, arithmetic, SQL, charts and REST")


if __name__ == "__main__":
    verify()
