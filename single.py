from live import *

if __name__ == "__main__":
    assert count("audit") == 0
    batch("start", [service("T01", "CASE-01")[0]], "service_log", 1)
