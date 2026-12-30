"""Per-request accounting for the measured ADK read tools."""
from datetime import datetime, timezone
from time import monotonic


class ToolTrace:
    def __init__(self, budget):
        self.budget = budget
        self.entries = []

    def __call__(self, name, tool, *args, **kwargs):
        if len(self.entries) >= self.budget:
            raise RuntimeError("Tool budget exceeded")
        item = dict(name=name, at=datetime.now(timezone.utc).isoformat(), status="error")
        self.entries.append(item)
        start = monotonic()
        try:
            result = tool(*args, **kwargs)
            item["status"] = "ok"
            item["result"] = "returned"
            if isinstance(result, dict):
                item["result"] = result.get("status", result.get("assessment_id", "returned"))
                if "rows" in result:
                    item["rows"] = len(result["rows"])
            return result
        finally:
            item["elapsed_ms"] = round((monotonic()-start)*1000, 3)


def direct(name, tool, *args, **kwargs):
    return tool(*args, **kwargs)
