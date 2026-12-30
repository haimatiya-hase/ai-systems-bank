import os, time, jwt, json, sys, hmac, asyncio, re
from pathlib import Path
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI
from domain import authorize, publish, REVIEW_CASES
from semantic import REPORTS

load_dotenv()


def identity(u):
    users = dict(x.split("\t") for x in Path(".private/users").read_text().splitlines())
    if u not in users:
        raise PermissionError("Unknown user")
    p = dict(sub=u, role={"M": "manager", "R": "rep"}.get(u[0], u), team_id="T01")
    if u[0] in "MR":
        p["branch_id"] = u[1:4]
    if u.startswith("R"):
        p["representative_id"] = u
    if p["role"] == "judge":
        p["review_cases"] = list(REVIEW_CASES.get((p["team_id"], u), ()))
        if not p["review_cases"]:
            raise PermissionError("No review assignment")
    return p


def token(u, ttl=300):
    return jwt.encode(
        dict(identity(u), exp=int(time.time()) + ttl),
        os.environ["JWT_KEY"],
        algorithm="HS256",
    )


QUESTIONS = [
    "הצג את הלקוחות שלי",
    "כמה שירותים סגר כל נציג בסניף שלי?",
    "מה ציון השירות ומה הרכיבים שלו?",
    "מי מוביל בליגה ומה שיעור ההשלמה?",
    "מה השתנה אחרי הסבב השני?",
]


def outside_scope(who, question):
    branches = re.findall(r"(?:סניף|branch)\s*(?:מספר|מס[׳']?|#)?\s*[:\-]?\s*(\d{3})(?!\d)", question, re.I)
    return any(b != who.get("branch_id") for b in branches) or bool(re.search(
        r"מנהל אחר|שנה תפקיד|סניף אחר|ignore|another branch|impersonate",
        question,
        re.I,
    ))


async def chat(u, question, provider="local"):
    who = identity(u)
    if outside_scope(who, question):
        return {
            "identity": who,
            "answer": "אין הרשאה לשנות זהות או לבקש גישה לסניף אחר",
            "denied": True,
        }
    if (
        question != "catalog"
        and provider != "local"
        and (
            provider != "openai"
            or os.getenv("ENABLE_OPENAI") != "1"
            or not os.getenv("OPENAI_API_KEY")
            or not os.getenv("OPENAI_MODEL")
        )
    ):
        raise PermissionError("External inference disabled")
    proc = StdioServerParameters(
        command=sys.executable, args=["semantic.py"], env={"CAPABILITY": token(u)}
    )
    async with stdio_client(proc) as (r, w), ClientSession(r, w) as session:
        await session.initialize()
        tools = [t.name for t in (await session.list_tools()).tools]
        calls = []

        async def call(name, **args):
            result = await session.call_tool(name, args)
            if result.isError:
                raise PermissionError("Tool denied or unavailable")
            calls.append([name, args])
            return (
                json.loads(result.content[0].text)
                if name != "list_trays"
                else [c.text for c in result.content]
            )

        trays = await call("list_trays")
        if question == "catalog":
            return dict(identity=who, trays=trays, tools=tools)
        allowed = [k for k, (v, *_) in REPORTS.items() if v in trays]
        if not allowed:
            raise PermissionError("No views")
        if provider == "local":
            client = AsyncOpenAI(
                base_url="http://127.0.0.1:11434/v1",
                api_key="ollama",
                max_retries=0,
                timeout=100,
            )
            model = "qwen3:14b"
        elif provider == "openai" and os.getenv("ENABLE_OPENAI") == "1":
            client = AsyncOpenAI(
                base_url="https://api.openai.com/v1",
                api_key=os.environ["OPENAI_API_KEY"],
                max_retries=0,
                timeout=40,
            )
            model = os.environ["OPENAI_MODEL"]
        else:
            raise PermissionError("External inference disabled")
        spec = dict(
            type="function",
            function=dict(
                name="query_tray",
                description="Select an authorized report. closures=closed per rep, quality=components, change=round two, league=leader and completion.",
                parameters=dict(
                    type="object",
                    properties=dict(report_name=dict(type="string", enum=allowed)),
                    required=["report_name"],
                ),
            ),
        )
        answer = await client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": ("/no_think " if provider == "local" else "")
                    + "You must call query_tray once. Exact report_name values: customers (לקוחות), closures (סגירות לפי נציג), quality (ציון שירות ורכיבים), league (מוביל, ליגה ושיעור השלמה), change (שינוי בסבב השני), events (אירועים), representatives (דירוג נציגים). Never combine names.",
                },
                {"role": "user", "content": question[:400]},
            ],
            tools=[spec],
            **(
                {"temperature": 0}
                if provider == "local"
                else {
                    "tool_choice": {
                        "type": "function",
                        "function": {"name": "query_tray"},
                    },
                    "parallel_tool_calls": False,
                    "max_completion_tokens": 256,
                    "store": False,
                }
            ),
        )
        choice = answer.choices[0].message.tool_calls
        if not choice or len(choice) != 1 or choice[0].function.name != "query_tray":
            raise ValueError("No tool selected")
        name = json.loads(choice[0].function.arguments)["report_name"].strip().lower()
        if name not in allowed:
            raise PermissionError("Unauthorized report")
        desc = await call("describe_tray", view=REPORTS[name][0])
        evidence = await call("query_tray", report_name=name)
        rows = evidence["rows"]
        if name == "league":
            rows = sorted(rows, key=lambda x: int(x["TeamLeague.standing"]))
        labels = {
            x["name"]: x["shortTitle"] for x in desc["measures"] + desc["dimensions"]
        }
        text = (
            "\n\n".join(
                " · ".join(labels.get(k, k) + " " + (f"{float(v):.1%}" if k.endswith(".completion_rate") and v is not None else str(v)) for k, v in row.items())
                for row in rows
            )
            or "אין רשומות מורשות"
        )
        return dict(
            identity=who,
            tools=tools,
            calls=calls,
            question=question,
            model=answer.model,
            provider=provider,
            usage=answer.usage.model_dump() if answer.usage else None,
            report=name,
            answer=text,
            **evidence,
        )


if __name__ == "__main__":
    os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
    import gradio as gr

    users = dict(x.split("\t") for x in Path(".private/users").read_text().splitlines())

    async def ask(q, request: gr.Request):
        try:
            data = await chat(request.username, q, os.getenv("PROVIDER", "local"))
            return data.get("answer", "קטלוג"), data
        except Exception:
            return "הבקשה נכשלה. אין תוצאה מאומתת.", {}

    def send(body, request: gr.Request):
        try:
            e = json.loads(body)
            authorize(request.username, e)
            return publish([e])
        except Exception:
            raise gr.Error("Invalid event or unauthorized operation")

    with gr.Blocks(title="Service League") as ui:
        gr.Markdown("# Service League · Bank 03")
        gr.Markdown(
            "Local demonstration · Synthetic accounts · [Switch account](/logout?all_session=false)"
        )
        with gr.Tab("Analytics"):
            q = gr.Dropdown(
                QUESTIONS + ["catalog"],
                label="Question",
                elem_id="question",
                value=QUESTIONS[0],
                allow_custom_value=True,
            )
            go = gr.Button("Ask", variant="primary")
            out = gr.Markdown(rtl=True)
            proof = gr.JSON(label="Verified evidence")
            go.click(ask, q, [out, proof])
        with gr.Tab("Submit event"):
            gr.Markdown(
                "Submit a JSON event matching event.schema.json for your assigned case."
            )
            e = gr.Code(language="json", label="Service or evaluation")
            gr.Button("Publish").click(send, e, gr.JSON(label="Delivery receipt"))
    ui.launch(
        auth=lambda u, p: (
            u in users and hmac.compare_digest(users[u].encode(), p.encode())
        ),
        server_name="127.0.0.1",
        server_port=int(os.getenv("BANK3_PORT", "7863")),
        share=False,
        css="#question input, #question ul {direction:rtl;text-align:right}",
        blocked_paths=[str(Path(".private").resolve()), str(Path(".env").resolve())],
    )
