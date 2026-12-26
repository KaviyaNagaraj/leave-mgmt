import pytest

from accounts.models import User
from leaves.models import Holiday, LeaveRequest
from tests.helpers import client_for

pytestmark = pytest.mark.django_db


@pytest.fixture
def peer(db, manager):
    return User.objects.create_user(
        "peer", password="Pass@1234", role=User.Role.EMPLOYEE, manager=manager
    )


def make_leave(user, leave_type, start, end, status="PENDING"):
    return LeaveRequest.objects.create(
        user=user, leave_type=leave_type, from_date=start, to_date=end, status=status
    )


def test_calendar_scoping(emp_api, mgr_api, hr_api, other_mgr_api, employee, peer, employee2,
                          leave_type):
    make_leave(employee, leave_type, "2030-03-04", "2030-03-05", "APPROVED")
    make_leave(peer, leave_type, "2030-03-06", "2030-03-06")
    make_leave(employee2, leave_type, "2030-03-07", "2030-03-07", "APPROVED")
    make_leave(employee, leave_type, "2030-03-11", "2030-03-11", "REJECTED")   # never shown

    def names(api):
        data = api.get("/api/leaves/calendar/?month=2030-03").data
        return sorted(item["username"] for item in data["leaves"])

    assert names(emp_api) == ["emp", "peer"]                  # self + teammate, not emp2
    assert names(mgr_api) == ["emp", "peer"]                  # own team
    assert names(other_mgr_api) == ["emp2"]
    assert names(hr_api) == ["emp", "emp2", "peer"]


def test_calendar_hides_reason_and_includes_holidays(emp_api, employee, leave_type):
    lv = make_leave(employee, leave_type, "2030-03-04", "2030-03-05")
    lv.reason = "private reason"
    lv.save()
    Holiday.objects.create(date="2030-03-20", name="Spring Day")
    data = emp_api.get("/api/leaves/calendar/?month=2030-03").data
    assert "reason" not in data["leaves"][0]
    assert data["holidays"] == [{"date": "2030-03-20", "name": "Spring Day"}]
    assert data["month"] == "2030-03"


def test_calendar_includes_leave_spanning_months(emp_api, employee, leave_type):
    make_leave(employee, leave_type, "2030-02-27", "2030-03-02")
    assert len(emp_api.get("/api/leaves/calendar/?month=2030-03").data["leaves"]) == 1
    assert len(emp_api.get("/api/leaves/calendar/?month=2030-04").data["leaves"]) == 0


def test_calendar_defaults_to_current_month(emp_api):
    assert emp_api.get("/api/leaves/calendar/").status_code == 200


@pytest.mark.parametrize("month", ["2030-13", "2030", "abc", "2030-1", "0001-01", "9999-12"])
def test_calendar_rejects_bad_month(emp_api, month):
    assert emp_api.get(f"/api/leaves/calendar/?month={month}").status_code == 400


def test_preview_warns_about_teammates(emp_api, peer, leave_type):
    make_leave(peer, leave_type, "2030-03-05", "2030-03-06", "APPROVED")
    r = emp_api.get("/api/leaves/preview/?from_date=2030-03-06&to_date=2030-03-08")
    assert [c["username"] for c in r.data["team_conflicts"]] == ["peer"]
    clear = emp_api.get("/api/leaves/preview/?from_date=2030-03-11&to_date=2030-03-12")
    assert clear.data["team_conflicts"] == []


def test_conflicts_endpoint(emp_api, mgr_api, hr_api, other_mgr_api, employee, peer, leave_type):
    mine = make_leave(employee, leave_type, "2030-03-05", "2030-03-07")
    make_leave(peer, leave_type, "2030-03-06", "2030-03-06", "APPROVED")
    make_leave(peer, leave_type, "2030-03-20", "2030-03-21")           # far away
    make_leave(peer, leave_type, "2030-03-06", "2030-03-06", "REJECTED")  # ignored

    r = mgr_api.get(f"/api/leaves/{mine.pk}/conflicts/")
    assert r.status_code == 200 and r.data["count"] == 1
    assert r.data["conflicts"][0]["username"] == "peer"
    assert hr_api.get(f"/api/leaves/{mine.pk}/conflicts/").data["count"] == 1
    assert emp_api.get(f"/api/leaves/{mine.pk}/conflicts/").status_code == 403
    assert other_mgr_api.get(f"/api/leaves/{mine.pk}/conflicts/").status_code == 404


def test_conflicts_for_user_without_manager(hr_api, mgr_api, manager, leave_type):
    own = make_leave(manager, leave_type, "2030-03-05", "2030-03-07")
    assert hr_api.get(f"/api/leaves/{own.pk}/conflicts/").data["count"] == 0
    assert client_for(manager).get(f"/api/leaves/{own.pk}/conflicts/").data["count"] == 0
