import datetime

import pytest
from django.core.management import call_command

from audit.models import AuditLog
from leaves.models import Holiday, LeaveBalance, LeaveRequest
from leaves.workdays import count_working_days, day_breakdown

pytestmark = pytest.mark.django_db

MON = datetime.date(2030, 1, 7)  # a Monday


def d(offset):
    return MON + datetime.timedelta(days=offset)


def test_weekends_are_skipped():
    assert count_working_days(MON, d(6)) == 5          # Mon..Sun
    assert count_working_days(d(5), d(6)) == 0         # Sat..Sun only
    days, skipped = day_breakdown(d(4), d(7))          # Fri..Mon
    assert days == 2
    assert [s["reason"] for s in skipped] == ["Weekend", "Weekend"]


def test_holidays_are_skipped():
    Holiday.objects.create(date=d(2), name="Founders Day")
    days, skipped = day_breakdown(MON, d(4))           # Mon..Fri
    assert days == 4
    assert skipped == [{"date": d(2).isoformat(), "reason": "Founders Day"}]


def test_apply_counts_working_days_and_deducts_them(emp_api, mgr_api, apply_leave, employee,
                                                    leave_type):
    Holiday.objects.create(date=d(1), name="Local holiday")
    r = apply_leave(emp_api, MON.isoformat(), d(6).isoformat())   # Mon..Sun
    assert r.status_code == 201 and r.data["days"] == 4           # 5 weekdays - 1 holiday
    mgr_api.post(f"/api/leaves/{r.data['id']}/approve/")
    bal = LeaveBalance.objects.get(user=employee, leave_type=leave_type)
    assert bal.remaining == 8


def test_weekend_only_request_is_rejected(emp_api, apply_leave):
    r = apply_leave(emp_api, d(5).isoformat(), d(6).isoformat())
    assert r.status_code == 400
    assert "weekends" in str(r.data)


def test_holiday_only_request_is_rejected(emp_api, apply_leave):
    Holiday.objects.create(date=d(1), name="Local holiday")
    assert apply_leave(emp_api, d(1).isoformat(), d(1).isoformat()).status_code == 400


def test_range_longer_than_a_year_rejected(emp_api, apply_leave):
    assert apply_leave(emp_api, "2030-01-01", "2031-06-01").status_code == 400


def test_days_do_not_change_when_holiday_added_later(emp_api, apply_leave):
    r = apply_leave(emp_api, MON.isoformat(), d(4).isoformat())
    Holiday.objects.create(date=d(1), name="Added later")
    assert LeaveRequest.objects.get(pk=r.data["id"]).days == 5


def test_preview_endpoint(emp_api, employee2):
    Holiday.objects.create(date=d(1), name="Local holiday")
    r = emp_api.get(f"/api/leaves/preview/?from_date={MON}&to_date={d(6)}")
    assert r.status_code == 200
    assert r.data["days"] == 4
    reasons = sorted(s["reason"] for s in r.data["skipped"])
    assert reasons == ["Local holiday", "Weekend", "Weekend"]
    assert r.data["team_conflicts"] == []


@pytest.mark.parametrize("query", [
    "", "?from_date=2030-01-07", "?from_date=bad&to_date=2030-01-08",
    "?from_date=2030-02-30&to_date=2030-03-01", "?from_date=2030-01-09&to_date=2030-01-07",
    "?from_date=2030-01-01&to_date=2032-01-01",
])
def test_preview_validation(emp_api, query):
    assert emp_api.get("/api/leaves/preview/" + query).status_code == 400


def test_preview_requires_login(client):
    url = "/api/leaves/preview/?from_date=2030-01-07&to_date=2030-01-08"
    assert client.get(url).status_code == 401


def test_holiday_crud_and_rbac(emp_api, hr_api):
    assert emp_api.get("/api/holidays/").status_code == 200
    body = {"date": "2030-08-15", "name": "Independence Day"}
    assert emp_api.post("/api/holidays/", body).status_code == 403
    r = hr_api.post("/api/holidays/", body)
    assert r.status_code == 201
    assert hr_api.post("/api/holidays/", body).status_code == 400          # unique date
    assert hr_api.get("/api/holidays/?year=2030").data["count"] == 1
    assert hr_api.get("/api/holidays/?year=2031").data["count"] == 0
    assert hr_api.patch(f"/api/holidays/{r.data['id']}/", {"name": "I-Day"}).status_code == 200
    assert hr_api.delete(f"/api/holidays/{r.data['id']}/").status_code == 204
    actions = set(AuditLog.objects.filter(model="Holiday").values_list("action", flat=True))
    assert actions == {"CREATE", "UPDATE", "DELETE"}


def test_holiday_str():
    assert "Founders" in str(Holiday.objects.create(date=MON, name="Founders Day"))


def test_seed_demo_creates_holidays():
    call_command("seed_demo")
    call_command("seed_demo")
    assert Holiday.objects.filter(date="2027-01-26").count() == 1
    assert Holiday.objects.count() == 12
