"""Publish to a fresh topic, certify the actual Doris result and save metadata."""

from bootstrap import *
from confluent_kafka.admin import AdminClient, NewTopic
from confluent_kafka import Producer
import subprocess, hashlib, time


def ingest(data, prefix):
    conf = {"bootstrap.servers": "127.0.0.1:39092"}
    name = (
        prefix
        + "_"
        + hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:12]
    )
    assert len({x["event_id"] for x in data}) == len(data)
    receipt = Path(".private/" + name + ".json")
    if receipt.exists():
        return json.loads(receipt.read_text())
    admin = AdminClient(conf)
    if name not in admin.list_topics(timeout=10).topics:
        admin.create_topics([NewTopic(name, 1, 1)])[name].result(timeout=20)
    p = Producer(conf)
    offsets = []

    def ack(err, msg):
        if not err:
            offsets.append(msg.offset())

    for x in data + data[:1]:
        p.produce(
            name,
            key=x["event_id"],
            value=json.dumps(x, sort_keys=True),
            on_delivery=ack,
        )
    assert not p.flush(30) and len(offsets) == len(data) + 1
    log = Path(".private/" + name + ".log")
    with log.open("w") as f:
        subprocess.run(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                "jobmanager",
                "flink",
                "run",
                "-c",
                "Snapshot",
                "/tmp/league.jar",
                name,
            ],
            stdout=f,
            stderr=f,
            check=True,
        )
    sql("refresh catalog lake")
    rows = [
        json.loads(r["payload"]) for r in sql("select payload from lake.bank." + name)
    ]
    assert sorted(rows, key=lambda x: x["event_id"]) == sorted(
        data, key=lambda x: x["event_id"]
    )
    h = token(Path(".private/reader").read_text())
    snapshot = requests.get(
        base + "catalog/v1/bank3/namespaces/bank/tables/" + name, headers=h
    ).json()["metadata"]["current-snapshot-id"]
    result = dict(
        table=name,
        snapshot=snapshot,
        distinct=len(rows),
        first=min(offsets),
        last=max(offsets),
        job=next(
            l.split()[-1]
            for l in log.read_text().splitlines()
            if "submitted with JobID" in l
        ),
    )
    receipt.write_text(json.dumps(result))
    return result


if __name__ == "__main__":
    import sys

    print(json.dumps(ingest(json.loads(Path(sys.argv[1]).read_text()), sys.argv[2])))
