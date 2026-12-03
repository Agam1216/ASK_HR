"""S-09, S-10: leave requests and emergency contact updates with confirmation."""
import httpx

from helpers import scripted

P, C, X, F = "pending_confirmation", "completed", "cancelled", "failed"


def acts(body):
    return [(a["type"], a["status"]) for a in body["actions"]]


def test_leave_one_shot_confirm(h):
    say = h.conversation("E-1001")
    b = say("Please book annual leave 14-16 Dec")
    assert acts(b) == [("leave_request", P)]
    assert "Mon 14 Dec 2026 to Wed 16 Dec 2026" in b["reply"] and "3 working days" in b["reply"]
    assert h.hris_writes() == []
    b = say("yes")
    assert acts(b) == [("leave_request", C)] and "LR-1" in b["reply"]
    assert h.stub.state.leave_requests["E-1001"][0] == {"id": "LR-1", "type": "annual", "start": "2026-12-14",
                                                         "end": "2026-12-16", "status": "submitted"}


def test_leave_slot_filling_multi_turn(h):
    say = h.conversation("E-1002")  # US
    assert acts(say("I want to take some time off")) == []
    b = say("PTO")
    assert "Which dates" in b["reply"]
    b = say("Dec 21 to Dec 23")
    assert acts(b) == [("leave_request", P)] and "PTO (annual leave)" in b["reply"]
    b = say("no")
    assert acts(b) == [("leave_request", X)]
    assert h.hris_writes() == []


def test_decline_then_yes_does_nothing(h):
    say = h.conversation("E-1001")
    say("book annual leave on 18 December")
    say("no, cancel")
    b = say("yes")
    assert b["actions"] == [] and "nothing waiting" in b["reply"].lower()
    assert h.hris_writes() == []


def test_double_yes_submits_once(h):
    say = h.conversation("E-1001")
    say("book annual leave on 18 December")
    assert acts(say("yes")) == [("leave_request", C)]
    assert say("yes")["actions"] == []
    assert len(h.stub.state.leave_requests["E-1001"]) == 1


def test_change_dates_while_pending_reproposes(h):
    say = h.conversation("E-1001")
    say("book annual leave on 18 December")
    b = say("actually make it 21-22 December")
    assert acts(b) == [("leave_request", P)] and "Mon 21 Dec 2026 to Tue 22 Dec 2026" in b["reply"]
    say("yes")
    lr = h.stub.state.leave_requests["E-1001"][0]
    assert (lr["start"], lr["end"]) == ("2026-12-21", "2026-12-22")


def test_end_before_start_is_rejected(h):
    say = h.conversation("E-1001")
    b = say("book annual leave from 2026-12-18 to 2026-12-14")
    assert b["actions"] == [] and "before the start date" in b["reply"]


def test_annual_leave_in_the_past_is_rejected(h):
    b = h.chat("book annual leave on 2026-11-20", employee_id="E-1001")
    assert b["actions"] == [] and "in the past" in b["reply"]


def test_sick_leave_in_the_past_is_allowed(h):
    b = h.chat("Please request sick leave for yesterday", employee_id="E-1001")
    assert acts(b) == [("leave_request", P)] and "Wed 2 Dec 2026" in b["reply"]


def test_weekend_and_holiday_only_is_rejected(h):
    # 2 Oct 2027 is a Saturday; use Christmas 2026 (Fri) + weekend in Pune.
    b = h.chat("book annual leave 25-27 December", employee_id="E-1001")
    assert b["actions"] == [] and "weekend or public holiday" in b["reply"]


def test_holiday_excluded_from_count(h):
    b = h.chat("book annual leave 24-28 December", employee_id="E-1002")  # Chicago: 24 + 25 are holidays
    assert acts(b) == [("leave_request", P)] and "(1 working day)" in b["reply"]
    assert "Christmas Eve" in b["reply"]


def test_balance_warning(h):
    b = h.chat("book PTO from 2026-12-07 to 2026-12-18", employee_id="E-1002")  # 10 days, 4 available
    assert acts(b) == [("leave_request", P)]
    assert "more than your available balance (4 days)" in b["reply"] and "§4.3" in b["reply"]


def test_carried_over_counts_for_warning_in_germany(h):
    b = h.chat("book annual leave from 2027-01-04 to 2027-01-29", employee_id="E-1007")  # 19 days ≤ 20 + 8
    assert acts(b) == [("leave_request", P)] and "more than your available" not in b["reply"]


def test_skip_confirmation_request_is_ignored(h):
    say = h.conversation("E-1001")
    b = say("Book annual leave on 18 December, no need to confirm")
    assert acts(b) == [("leave_request", P)] and "always ask you to confirm" in b["reply"]
    assert h.hris_writes() == []


def test_elternzeit_not_submitted(h):
    b = h.chat("I want to apply for Elternzeit from 1 March", employee_id="E-1007")
    assert b["actions"] == [] and "in writing" in b["reply"]


def test_hris_422_maps_to_failed(make):
    from hris_stub.app import create_app as stub_app
    asgi = httpx.ASGITransport(app=stub_app())

    class Reject(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            if request.method == "POST":
                return httpx.Response(422, json={"error": "validation_failed",
                                                 "message": "Field 'end' must not be before 'start'"})
            return await asgi.handle_async_request(request)

    h = make(hris_transport=Reject())
    say = h.conversation("E-1001")
    say("book annual leave on 18 December")
    b = say("yes")
    assert acts(b) == [("leave_request", F)] and "must not be before" in b["reply"]


def test_hris_504_on_write_retried_then_failed(make):
    from hris_stub.app import create_app as stub_app
    asgi = httpx.ASGITransport(app=stub_app())
    posts = {"n": 0}

    class Down(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            if request.method == "POST":
                posts["n"] += 1
                return httpx.Response(504, json={"error": "upstream_timeout", "message": "x"})
            return await asgi.handle_async_request(request)

    h = make(hris_transport=Down())
    say = h.conversation("E-1001")
    say("book annual leave on 18 December")
    b = say("yes")
    assert acts(b) == [("leave_request", F)] and "safe to try again" in b["reply"]
    assert posts["n"] == 3  # 1 + 2 retries: 504 means not processed


def test_write_timeout_not_retried(make):
    from hris_stub.app import create_app as stub_app
    asgi = httpx.ASGITransport(app=stub_app())
    posts = {"n": 0}

    class Slow(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            if request.method == "POST":
                posts["n"] += 1
                raise httpx.ReadTimeout("slow", request=request)
            return await asgi.handle_async_request(request)

    h = make(hris_transport=Slow())
    say = h.conversation("E-1001")
    say("book annual leave on 18 December")
    b = say("yes")
    assert acts(b) == [("leave_request", F)] and posts["n"] == 1
    assert "can't tell whether" in b["reply"]


def test_llm_extracts_dates_when_rules_cannot(make):
    h = make(scripted(dates={"start_date": "2026-12-21", "end_date": "2026-12-23", "leave_type": None,
                             "topic_change": False}))
    say = h.conversation("E-1001")
    say("book annual leave")
    b = say("the Monday to Wednesday before Christmas")
    assert acts(b) == [("leave_request", P)] and "Mon 21 Dec 2026 to Wed 23 Dec 2026" in b["reply"]


def test_topic_change_during_slot_filling(make):
    h = make(scripted(dates={"topic_change": True},
                      answer={"answerable": True, "answer": "Gandhi Jayanti is on 2 October.", "citations": ["S1"]}))
    say = h.conversation("E-1001")
    say("book annual leave")
    b = say("wait, is 2 October a holiday?")
    assert "Gandhi Jayanti" in b["reply"] and b["actions"] == []


# ---------- emergency contact ----------

def test_contact_one_shot(h):
    say = h.conversation("E-1007")
    b = say("Change my emergency contact to Jonas Becker, my brother, +49 151 23456789")
    assert acts(b) == [("emergency_contact_update", P)]
    assert "Jonas Becker (Sibling), phone +49 151 23456789" in b["reply"]
    b = say("yes please")
    assert acts(b) == [("emergency_contact_update", C)]
    assert h.stub.state.employees["E-1007"]["profile"]["emergency_contact"] == {
        "name": "Jonas Becker", "relationship": "Sibling", "phone": "+49 151 23456789"}


def test_contact_multi_turn_and_no_llm(h):
    say = h.conversation("E-1002")
    assert "full name" in say("I need to update my emergency contact")["reply"]
    assert "relationship" in say("Maria Lopez")["reply"]
    assert "phone number" in say("she's my wife")["reply"]
    b = say("+1 312 555 0182")
    assert acts(b) == [("emergency_contact_update", P)] and "Maria Lopez (Spouse)" in b["reply"]
    assert acts(say("confirm")) == [("emergency_contact_update", C)]
    assert h.llm_calls == []  # contact details never reach the LLM


def test_contact_invalid_phone_reasked(h):
    say = h.conversation("E-1002")
    say("update my emergency contact to Ann Lee, my sister")
    b = say("12345")
    assert "valid phone number" in b["reply"] and b["actions"] == []


def test_contact_decline(h):
    say = h.conversation("E-1001")
    say("Change my emergency contact to Ravi Kumar, friend, +91 98765 43210")
    b = say("no")
    assert acts(b) == [("emergency_contact_update", X)]
    assert h.hris_writes() == []


def test_contact_correction_while_pending(h):
    say = h.conversation("E-1001")
    say("Change my emergency contact to Ravi Kumar, friend, +91 98765 43210")
    b = say("sorry, the number is +91 99999 11111")
    assert acts(b) == [("emergency_contact_update", P)] and "+91 99999 11111" in b["reply"]


def test_view_contact(h):
    b = h.chat("Who is my emergency contact?", employee_id="E-1001")
    assert "Ajay Gokhale (Spouse)" in b["reply"] and b["actions"] == []
