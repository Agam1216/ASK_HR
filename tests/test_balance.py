"""S-08: leave balance."""
import httpx


def test_india_balance(h):
    body = h.chat("What is my leave balance?", employee_id="E-1001")
    assert "8.5 days available" in body["reply"] and "9.5 days taken" in body["reply"]
    assert "Sick and casual leave: 8 days available" in body["reply"]
    assert body["actions"] == []


def test_germany_carried_over_reported_separately(h):
    body = h.chat("How many days do I have left?", employee_id="E-1007")
    assert "20 days available" in body["reply"]
    assert "Carried over from 2025: 8 days" in body["reply"]
    assert "does not include them" in body["reply"]
    assert "medical certificate is needed from day 4" in body["reply"]


def test_first_month_pending_explained(h):
    body = h.chat("What is my leave balance?", employee_id="E-1044")
    assert "hasn't been credited yet" in body["reply"]
    assert "month-end payroll" in body["reply"]
    assert "§3.2 Joining month" in body["reply"]


def test_transfer_noted(h):
    body = h.chat("What is my leave balance?", employee_id="E-1139")
    assert "transfer from India to Germany on 1 September 2026" in body["reply"]


def test_balance_uses_no_llm(h):
    h.chat("What is my leave balance?", employee_id="E-1001")
    assert h.llm_calls == []


def test_hris_504_is_retried_then_succeeds(make):
    from hris_stub.app import create_app as stub_app
    stub = stub_app()
    asgi = httpx.ASGITransport(app=stub)
    state = {"n": 0}

    class Flaky(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            if request.url.path.endswith("/leave-balance") and state["n"] < 2:
                state["n"] += 1
                return httpx.Response(504, json={"error": "upstream_timeout", "message": "x"})
            return await asgi.handle_async_request(request)

    h = make(hris_transport=Flaky())
    body = h.chat("What is my leave balance?", employee_id="E-1001")
    assert state["n"] == 2 and "8.5 days available" in body["reply"]


def test_hris_down_is_graceful(make):
    from hris_stub.app import create_app as stub_app
    asgi = httpx.ASGITransport(app=stub_app())

    class BalanceDown(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            if request.url.path.endswith("/leave-balance"):
                return httpx.Response(504, json={"error": "upstream_timeout", "message": "x"})
            return await asgi.handle_async_request(request)

    h = make(hris_transport=BalanceDown())
    body = h.chat("What is my leave balance?", employee_id="E-1001")
    assert "can't reach the HR system" in body["reply"] and body["actions"] == []
