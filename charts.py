"""Provision and then query persisted Superset charts through its native API."""

import requests, json, os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


class Board:
    def __init__(self):
        self.session = requests.Session()
        self.url = "http://127.0.0.1:18088/api/v1/"
        r = self.call(
            "POST",
            "security/login",
            dict(
                username="admin",
                password=os.environ["ADMIN_KEY"],
                provider="db",
                refresh=True,
            ),
        )
        self.session.headers.update({"Authorization": "Bearer " + r["access_token"]})
        self.session.headers.update(
            {
                "X-CSRFToken": self.call("GET", "security/csrf_token/")["result"],
                "Referer": self.url,
            }
        )

    def call(self, method, path, data=None):
        r = self.session.request(method, self.url + path, json=data, timeout=120)
        if not r.ok:
            raise RuntimeError(
                path, r.status_code, r.text[:300].replace(os.environ["SQL_KEY"], "***")
            )
        return r.json()

    def create(self, view="TeamLeague", dim="team_id", spec=None, uri=None):
        spec = spec or {
            "League standings": ["standing", "league_score", "total_points"],
            "Service completion": [
                "approved_cases",
                "completion_rate",
                "round_two_gain",
            ],
        }
        state = Path(".private/" + view + ".json")
        ids = json.loads(state.read_text()) if state.exists() else {}

        def put(key, path, fields):
            if key not in ids:
                ids[key] = self.call("POST", path + "/", fields)["id"]
                state.write_text(json.dumps(ids))
            return ids[key]

        db = put(
            "db",
            "database",
            dict(
                database_name="Bank3 " + view,
                sqlalchemy_uri=uri
                or "postgresql+psycopg2://superset:"
                + os.environ["SQL_KEY"]
                + "@cube-superset:15432/cube?sslmode=disable",
                expose_in_sqllab=False,
                allow_dml=False,
                cache_timeout=-1,
            ),
        )
        ds = put(
            "dataset",
            "dataset",
            dict(
                database=db, schema="public", table_name=view, normalize_columns=False
            ),
        )
        metrics = [
            dict(
                metric_name=m,
                expression=f'MEASURE("{m}")',
                verbose_name=m.replace("_", " ").title(),
                d3format=".1%" if "rate" in m else ",.2f",
            )
            for ms in spec.values()
            for m in ms
        ]
        self.call("PUT", f"dataset/{ds}", dict(metrics=metrics, cache_timeout=-1))
        dash = put(
            "dashboard",
            "dashboard",
            dict(
                dashboard_title="Bank · " + view,
                slug="bank-" + view.lower(),
                published=True,
            ),
        )
        layout = {
            "DASHBOARD_VERSION_KEY": "v2",
            "ROOT_ID": dict(type="ROOT", id="ROOT_ID", children=["GRID_ID"]),
            "GRID_ID": dict(
                type="GRID", id="GRID_ID", children=["ROW-1"], parents=["ROOT_ID"]
            ),
            "ROW-1": dict(
                type="ROW",
                id="ROW-1",
                children=[],
                parents=["ROOT_ID", "GRID_ID"],
                meta=dict(background="BACKGROUND_TRANSPARENT"),
            ),
        }
        for name, ms in spec.items():
            form = dict(
                datasource=f"{ds}__table",
                viz_type="table",
                query_mode="aggregate",
                groupby=[dim],
                metrics=ms,
                row_limit=100,
                page_length=10,
                show_cell_bars=True,
                adhoc_filters=[],
                time_range="No filter",
                all_columns=[],
                order_by_cols=[],
                server_pagination=False,
            )
            query = dict(
                columns=[dim],
                metrics=ms,
                filters=[],
                row_limit=100,
                row_offset=0,
                is_timeseries=False,
                extras={"where": "", "having": ""},
                orderby=[[dim, True]],
                post_processing=[],
            )
            ctx = dict(
                datasource=dict(id=ds, type="table"),
                queries=[query],
                force=True,
                result_format="json",
                result_type="full",
                form_data=form,
            )
            chart = put(
                name,
                "chart",
                dict(
                    slice_name=name,
                    viz_type="table",
                    datasource_id=ds,
                    datasource_type="table",
                    params=json.dumps(form),
                    query_context=json.dumps(ctx),
                    dashboards=[dash],
                ),
            )
            form.update(slice_id=chart)
            self.call(
                "PUT",
                f"chart/{chart}",
                dict(params=json.dumps(form), query_context=json.dumps(ctx)),
            )
            key = "CHART-" + str(chart)
            layout["ROW-1"]["children"].append(key)
            layout[key] = dict(
                type="CHART",
                id=key,
                children=[],
                parents=["ROOT_ID", "GRID_ID", "ROW-1"],
                meta=dict(chartId=chart, sliceName=name, width=6, height=42),
            )
        self.call(
            "PUT",
            f"dashboard/{dash}",
            dict(position_json=json.dumps(layout), published=True),
        )
        print("Dashboard", dash)

    def read(self, view="TeamLeague"):
        ids = json.loads(Path(".private/" + view + ".json").read_text())
        out = {}
        for name, i in ids.items():
            if name in ["db", "dashboard", "dataset"]:
                continue
            chart = self.call("GET", f"chart/{i}")["result"]
            assert ids["dashboard"] in [x["id"] for x in chart["dashboards"]]
            ctx = json.loads(chart["query_context"])
            out[name] = self.call("POST", "chart/data", ctx)["result"][0]["data"]
        return out


if __name__ == "__main__":
    board = Board()
    board.create()
    print(board.read())
