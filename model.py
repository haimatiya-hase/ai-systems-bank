"""Compile the same scoring expression into private cubes and public views."""

from pathlib import Path
import json

base = "team_id branch_id manager_id representative_id customer_id case_id service_type"


def source(table, fields, numbers=""):
    cols = [f"get_json_string(payload,'$.{x}') AS {x}" for x in fields.split()]
    cols.extend(
        f"cast(get_json_string(payload,'$.{x}') as bigint) AS {x}"
        for x in numbers.split()
    )
    return "select " + ",".join(cols) + " from lake.bank." + table


a = source("allocation", base, "target wave")
h = source(
    "service_log",
    base + " service_id event_id event_type status occurred_at",
    "event_version closure delay_ms target",
)
e = source(
    "assessments",
    "service_id evaluation_id status",
    "evaluation_version closure q_units d_units rating",
)


def latest(q, v):
    return f"(select * from (select source_rows.*,row_number() over(partition by service_id order by {v} desc) as rn from ({q}) source_rows) ranked where rn=1)"


cur = latest(h, "event_version")
ev = latest(
    e + " where get_json_string(payload,'$.status')<>'draft'", "evaluation_version"
)
valid = f"""select s.*,e.evaluation_version,e.evaluation_id,
 e.q_units*12.5 as quality,(e.rating-1)*25 as satisfaction,
 case when s.delay_ms<=s.target*60000 then 100 when s.delay_ms<=s.target*90000 then 50 else 0 end as sla,
 e.d_units*12.5 as documentation
 from {cur} s join {ev} e on s.service_id=e.service_id and s.closure=e.closure
 where s.status='closed' and s.delay_ms>=0 and e.status='approved'"""
scored = f"""select component.*,cast(0.40*quality+0.25*satisfaction+0.20*sla+0.15*documentation as decimal(12,4)) as points from ({valid}) component"""
rep_base = f"""select a.*,u.service_id,v.points,v.quality,v.sla from ({a}) a left join ({cur}) u on a.team_id=u.team_id and a.case_id=u.case_id left join ({scored}) v on a.team_id=v.team_id and a.case_id=v.case_id"""
eligible = f"""select a.*,v.points,v.quality,v.sla from ({a}) a left join ({scored}) v
 on a.team_id=v.team_id and a.case_id=v.case_id"""
totals = f"""select team_id,sum(coalesce(points,0)) as total_points,
 sum(coalesce(points,0))*0.05 as league_score,count(points) as approved_cases,
 count(points)*0.05 as completion_rate,sum(coalesce(quality,0)) as total_quality,
 sum(case when wave=2 then coalesce(points,0) else 0 end)*0.05 as round_two_gain
 from ({eligible}) eligible group by team_id"""
league = f"""select totals.*,rank() over(order by league_score desc,approved_cases desc,total_quality desc) as standing from ({totals}) totals"""
reps = f"""select team_id,branch_id,manager_id,representative_id,count(service_id) as service_count,count(points) as completed,avg(points) as average_score,
 count(points)*1.0/count(*) as completion_rate,avg(case when sla=100 then 1.0 when sla is not null then 0.0 end) as on_target
 from ({rep_base}) eligible group by team_id,branch_id,manager_id,representative_id"""
reps = f"""select r.*,rank() over(partition by team_id order by average_score desc,completed desc) as standing from ({reps}) r"""
titles = dict(
    zip(
        "team_id branch_id manager_id representative_id customer_id case_id service_type service_id event_id event_type status occurred_at event_version evaluation_id evaluation_version quality satisfaction sla documentation points completed average_score completion_rate on_target total_points league_score approved_cases total_quality standing round_two_gain closed_count row_count".split(),
        "קבוצה סניף מנהל נציג לקוח מקרה סוג שירות אירוע פעולה מצב מועד גרסה הערכה גרסת_הערכה איכות שביעות_רצון זמן_תגובה תיעוד ציון הושלמו ממוצע שיעור_השלמה עמידה_ביעד נקודות ציון_ליגה מקרים_מאושרים סך_איכות דירוג תרומת_סבב_שני נסגרו רשומות".split(),
    )
)


titles["service_count"] = "מספר שירותים שנפתחו"
service_state = f"""select s.*,case when s.status='closed' and v.service_id is null then 1 else 0 end as pending
 from ({cur}) s left join ({valid}) v on s.team_id=v.team_id and s.service_id=v.service_id"""


def render():
    out = []

    def view(name, title, q, dim, num="", closed=False):
        dims = {
            k: dict(sql=k, type="string", title=titles[k].replace("_", " "))
            for k in dim.split()
        }
        measures = {
            k: dict(
                sql=k,
                type="max",
                title=titles[k].replace("_", " "),
                description="ערך בשורת הגרעין בלבד",
                format="percent" if k in ["on_target", "completion_rate"] else "number",
            )
            for k in num.split()
        }
        measures["row_count"] = dict(type="count", title="מספר רשומות")
        if closed:
            measures["open_count"] = dict(type="sum", sql="CASE WHEN status!='closed' THEN 1 ELSE 0 END", title="שירותים שטרם נסגרו")
            measures["pending_approval_count"] = dict(type="sum", sql="pending", title="שירותים סגורים ללא אישור תקף")
            measures["closed_count"] = dict(
                type="sum",
                sql="CASE WHEN status='closed' THEN 1 ELSE 0 END",
                title="שירותים סגורים",
            )
        obj = dict(
            public=False,
            sql=q,
            dimensions=dims,
            measures=measures,
            refreshKey={"every": "5 second"},
        )
        out.append(f"cube('Internal{name}', {json.dumps(obj, ensure_ascii=False)});")
        policies = []
        for group in (
            ["teacher", "manager", "rep", "judge", "league"]
            if name == "TeamLeague"
            else ["teacher", "manager", "rep", "judge"]
        ):
            if group == "judge" and name in ("Customers", "Representatives"):
                continue
            scope = (
                []
                if group == "teacher" or name == "TeamLeague"
                else ["team_id"]
                + {"manager": ["branch_id"], "rep": ["representative_id"], "judge": []}[
                    group
                ]
            )
            filters = ",".join(
                "{member:'"
                + k
                + "',operator:'equals',values:[securityContext."
                + k
                + "]}"
                for k in scope
            )
            if group == "judge" and name != "TeamLeague":
                filters += ",{member:'case_id',operator:'equals',values:securityContext.review_cases}"
            row = "filters:[" + filters + "]" if scope else "allow_all:true"
            policies.append(
                "{group:'"
                + group
                + "',member_level:{includes:'*'},row_level:{"
                + row
                + "}}"
            )
        out.append(
            "view('"
            + name
            + "',{title:'"
            + title
            + "',description:'"
            + title
            + " · נתוני הדגמה',public:true,access_policy:["
            + ",".join(policies)
            + "],cubes:[{join_path:Internal"
            + name
            + ",includes:"
            + json.dumps(list(dims) + list(measures))
            + "}]});"
        )

    view(
        "Customers",
        "לקוחות לפי שיוך",
        f"select distinct team_id,branch_id,manager_id,representative_id,customer_id from ({a}) roster",
        base.split(" case_id")[0],
    )
    view(
        "Representatives",
        "נציגים ודירוג בקבוצה",
        reps,
        "team_id branch_id manager_id representative_id",
        "service_count completed average_score completion_rate on_target standing",
    )
    view(
        "Service",
        "מצב שירות נוכחי",
        service_state,
        base + " service_id status event_version",
        closed=True,
    )
    view(
        "ServiceEvents",
        "אירועי שירות",
        h,
        base + " service_id event_id event_type occurred_at event_version status",
    )
    view(
        "ServiceQuality",
        "הערכה תקפה לסגירה",
        scored,
        base + " service_id evaluation_id evaluation_version",
        "quality satisfaction sla documentation points",
    )
    view(
        "TeamLeague",
        "ליגת השירות מתוך עשרים מקרים",
        league,
        "team_id",
        "league_score completion_rate approved_cases total_points total_quality standing round_two_gain",
    )
    Path("model/bank.js").write_text("\n".join(out))


if __name__ == "__main__":
    render()
