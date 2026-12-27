import secrets, os
from pathlib import Path

os.umask(0o077)
Path(".private/runtime").mkdir(parents=True, exist_ok=True)
if not Path(".env").exists():
    Path(".env").write_text(
        "".join(
            k + secrets.token_hex(24) + "\n"
            for k in Path(".env.example").read_text().splitlines()
            if k == "DORIS_ROOT="
            or (k.endswith("_KEY=") and not k.startswith("OPENAI"))
        )
    )
if not Path(".private/users").exists():
    Path(".private/users").write_text(
        "".join(
            u + "\t" + secrets.token_urlsafe(14) + "\n"
            for u in [
                "M101",
                "M202",
                "R1011",
                "R1012",
                "R2021",
                "R2022",
                "judge",
                "league",
                "teacher",
            ]
        )
    )
