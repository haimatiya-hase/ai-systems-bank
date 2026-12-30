import pytest
from bank import workflow as w
from bank.trace import ToolTrace


def test_clarification_blocks_old_offer(baseline):
    db = baseline
    try:
        oid = w.create_offer(db, "R001", "C001", "P01", requested=True)
        code = "NEEDS_CLARIFICATION"
        with pytest.raises(ValueError):
            w.record_human_decision(db, "R001", oid, code)
        for _ in range(2):
            assert w.record_human_decision(db, "R001", oid, code, "Confirm volume") == code
        assert w.get_operation_status(db, "R001", oid)["status"] == code
        with pytest.raises(PermissionError):
            w.get_operation_status(db, "C001", oid)
        with pytest.raises(PermissionError):
            w.record_human_decision(db, "C001", oid, "CUSTOMER_ACCEPTED")
        with pytest.raises(ValueError):
            w.record_human_decision(db, "R001", oid, "REP_APPROVED")
        assert db.execute("select count(*) n from human_decisions where offer_id=%s",(oid,)).fetchone()["n"] == 1
        fresh = w.create_offer(db, "R001", "C001", "P01", requested=True, q=7)
        assert fresh != oid and w.get_operation_status(db,"R001",fresh)["status"] == "PENDING_REP_REVIEW"
    finally:
        db.rollback()


def test_empty_graph_prevents_assignment(baseline, monkeypatch):
    db = baseline
    try:
        oid = w.create_offer(db, "R001", "C001", "P01", requested=True)
        w.record_human_decision(db, "R001", oid, "REP_APPROVED")
        monkeypatch.setattr(w,"query_customer_graph",lambda *args: {"query":"route","rows":[]})
        w.record_human_decision(db,"C001",oid,"CUSTOMER_DECLINED")
        assert db.execute("select assigned_retention_rep_id from retention_cases where offer_id=%s",(oid,)).fetchone()["assigned_retention_rep_id"] is None
    finally:
        db.rollback()


def test_trace_limits():
    trace = ToolTrace(1)
    assert trace("probe", lambda: 1) == 1
    with pytest.raises(RuntimeError):
        trace("blocked", lambda: 2)
    assert len(trace.entries) == 1 and trace.entries[0]["status"] == "ok"


@pytest.mark.parametrize("language", ["ui", "ui_en"])
def test_clarification_ui(baseline, monkeypatch, language):
    from contextlib import contextmanager
    from types import SimpleNamespace
    import importlib
    import asyncio
    from bank import team

    ui = importlib.import_module("bank." + language)

    @contextmanager
    def isolated():
        with baseline.transaction():
            yield baseline

    monkeypatch.setattr(ui, "connect", isolated)
    monkeypatch.setattr(team, "connect", isolated)
    monkeypatch.setenv("BANK4_FIXTURE", "1")
    try:
        oid = w.create_offer(baseline, "R001", "C001", "P01", requested=True)
        request = SimpleNamespace(username="R001")
        code = "NEEDS_CLARIFICATION"
        reply = asyncio.run(ui.handler(code)(
            oid, oid, "Verify <volume>", "UNKNOWN", False, request
        ))
        assert ui.LABEL[code] in reply[0]
        assert "Verify &lt;volume&gt;" in ui.show(oid, request)[0]
        with pytest.raises(PermissionError):
            ui.show(oid, SimpleNamespace(username="C001"))
    finally:
        baseline.rollback()
