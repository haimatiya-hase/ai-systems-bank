import requests, json, boto3, os
from dotenv import load_dotenv
from domain import *

load_dotenv()
env = os.environ
R = Path(".private/runtime")
base = "http://127.0.0.1:18181/api/"


def token(cred):
    r = requests.post(
        base + "catalog/v1/oauth/tokens",
        data=dict(
            grant_type="client_credentials",
            client_id=cred.split(":")[0],
            client_secret=cred.split(":")[1],
            scope="PRINCIPAL_ROLE:ALL",
        ),
        timeout=20,
    )
    r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def storage():
    return boto3.client(
        "s3",
        endpoint_url="http://127.0.0.1:19020",
        aws_access_key_id="labadmin",
        aws_secret_access_key=env["S3_KEY"],
        region_name="us-east-1",
    )


def setup():
    s = storage()
    if "bank3" not in [x["Name"] for x in s.list_buckets()["Buckets"]]:
        s.create_bucket(Bucket="bank3")
    auth = token("root:" + env["ROOT_KEY"])

    def api(method, path, data):
        r = requests.request(
            method, base + "management/v1/" + path, headers=auth, json=data, timeout=30
        )
        if r.status_code != 409:
            r.raise_for_status()
        return r.json() if r.content else {}

    api(
        "POST",
        "catalogs",
        {
            "catalog": dict(
                name="bank3",
                type="INTERNAL",
                properties={"default-base-location": "s3://bank3/"},
                storageConfigInfo=dict(
                    storageType="S3",
                    allowedLocations=["s3://bank3/"],
                    endpoint="http://minio:9000",
                    endpointInternal="http://minio:9000",
                    pathStyleAccess=True,
                    region="us-east-1",
                    stsUnavailable=True,
                ),
            )
        },
    )
    for role in ["reader", "writer"]:
        f = Path(".private") / role
        if not f.exists():
            c = api(
                "POST",
                "principals",
                dict(
                    principal=dict(name=role, properties={}),
                    credentialRotationRequired=False,
                ),
            )["credentials"]
            f.write_text(c["clientId"] + ":" + c["clientSecret"])
            f.chmod(0o600)
        for path, key in [
            ("principal-roles", "principalRole"),
            ("catalogs/bank3/catalog-roles", "catalogRole"),
        ]:
            api("POST", path, {key: dict(name=role, properties={})})
        for grant in (
            "CATALOG_READ_PROPERTIES CATALOG_READ_CONFIG NAMESPACE_LIST NAMESPACE_READ_PROPERTIES VIEW_LIST TABLE_LIST TABLE_READ_PROPERTIES TABLE_READ_DATA"
            + (" CATALOG_MANAGE_CONTENT" if role == "writer" else "")
        ).split():
            api(
                "PUT",
                f"catalogs/bank3/catalog-roles/{role}/grants",
                dict(grant=dict(type="catalog", privilege=grant)),
            )
        api(
            "PUT",
            f"principals/{role}/principal-roles",
            dict(principalRole=dict(name=role)),
        )
        api(
            "PUT",
            f"principal-roles/{role}/catalog-roles/bank3",
            dict(catalogRole=dict(name=role)),
        )
    (R / "catalog").write_text(
        Path("flink.sql")
        .read_text()
        .format(writer=Path(".private/writer").read_text(), S3_KEY=env["S3_KEY"])
    )
    (R / "cases").write_text(
        json.dumps([allocation(t, c) for t in TEAMS for c in CASES])
    )
    from confluent_kafka.admin import AdminClient, NewTopic

    client = AdminClient({"bootstrap.servers": "127.0.0.1:39092"})
    present = client.list_topics(timeout=12).topics
    if all(n in present for n in ["services", "evaluations", "rejected"]):
        return
    for future in client.create_topics(
        [
            NewTopic(n, 1, 1)
            for n in ["services", "evaluations", "rejected"]
            if n not in present
        ]
    ).values():
        future.result()


def sql(q):
    import pymysql

    with pymysql.connect(
        host="127.0.0.1",
        port=19030,
        user="root",
        password=env["DORIS_ROOT"] if Path(".private/dbinit").exists() else "",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute(q)
            return list(cur.fetchall())


def doris():
    if not Path(".private/dbinit").exists():
        sql("SET PASSWORD = PASSWORD('%s')" % env["DORIS_ROOT"])
        Path(".private/dbinit").touch()
    sql(
        Path("catalog.sql")
        .read_text()
        .format(reader=Path(".private/reader").read_text(), S3_KEY=env["S3_KEY"])
    )
    sql(
        "CREATE USER IF NOT EXISTS 'bankreader'@'%%' IDENTIFIED BY '%s'" % env["DB_KEY"]
    )
    for name in ["service_log", "allocation", "assessments"]:
        sql(f"GRANT SELECT_PRIV ON lake.bank.{name} TO 'bankreader'@'%'")
    print(sql("show tables from lake.bank"))


if __name__ == "__main__":
    import sys

    (doris if "doris" in sys.argv else setup)()
