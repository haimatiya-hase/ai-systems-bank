"""Authenticated direct API checks. The positive write is an intentional replay."""

import os
from gradio_client import Client
from gradio_client.exceptions import AppError
from domain import *


def check():
    users = dict(x.split("\t") for x in Path(".private/users").read_text().splitlines())

    def login(n):
        return Client(
            "http://127.0.0.1:" + os.getenv("BANK3_PORT", "7863") + "/",
            auth=(n, users[n]),
            verbose=False,
        )

    rep = login("R1011")
    mgr = login("M101")
    log = []
    valid = service("T01", "CASE-01")[0]
    for actor, e in [
        (rep, dict(evaluation("T01", "CASE-01"), actor="R1011", approver="R1011")),
        (rep, dict(valid, manager_id="M202")),
        (mgr, valid),
    ]:
        try:
            actor.predict(json.dumps(e), api_name="/send")
        except AppError as err:
            log.append(dict(input=e, expected="deny", actual=str(err)[:135]))
        else:
            raise AssertionError("Write access")
    offset = rep.predict(json.dumps(valid), api_name="/send")
    catalog = mgr.predict("catalog", api_name="/ask")
    reply = mgr.predict("הצג את הלקוחות שלי", api_name="/ask")
    assert "T01C1011" in str(reply) and "T01C202" not in str(reply), str(reply)[:160]
    Path("proof/ui.json").write_text(
        json.dumps(
            dict(rejections=log, replay=offset, catalog=catalog, reply=reply),
            ensure_ascii=False,
            indent=2,
        )
    )
    print("UI verified")


if __name__ == "__main__":
    check()
