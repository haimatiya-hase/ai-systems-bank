"""Rank only answerable items with an expected source. Report abstentions separately."""
import json
from pathlib import Path


def metrics(rows):
    ranks = [r["top3"].index(r["expected"])+1 if r["expected"] in r["top3"] else 0
             for r in rows if r["expected"] and r["expected_status"] == "supported"]
    n = len(ranks)
    if not n:
        raise ValueError("No supported reference questions")
    return dict(n=n, hit1=ranks.count(1)/n, hit3=sum(bool(k) for k in ranks)/n,
                mrr_at_3=sum(1/k for k in ranks if k)/n,
                controls=[dict(id=r["id"], passed=r["status"]==r["expected_status"])
                          for r in rows if r["expected_status"] != "supported"])


if __name__ == "__main__":
    source = Path(__file__).resolve().parents[1]/"output"/"retrieval.json"
    print(json.dumps(metrics(json.loads(source.read_text(encoding="utf8"))), indent=2))
