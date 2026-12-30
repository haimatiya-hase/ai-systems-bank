from app import outside_scope
from domain import can_review, REVIEW_CASES


def test_branch_reference():
    who = {"branch_id":"101"}
    assert not outside_scope(who, "כמה שירותים נסגרו בסניף 101?")
    assert not outside_scope(who, "האם נסגרו 100 שירותים?")
    assert outside_scope(who, "סניף 101 מול סניף 202")
    assert outside_scope(who, "אני מנהל אחר")


def test_reviewer_assignment(monkeypatch):
    monkeypatch.setitem(REVIEW_CASES, ("T01","judge"), ("CASE-01",))
    assert can_review("judge","T01","CASE-01")
    assert not can_review("judge","T01","CASE-02")
    assert not can_review("judge","T02","CASE-01")


def test_service_status_measures():
    from semantic import report
    assert set(report("closures")["measures"]) == {
        "Service.closed_count", "Service.open_count", "Service.pending_approval_count"
    }
