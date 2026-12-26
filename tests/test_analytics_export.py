import csv
import datetime
import io

import pytest

from accounts.models import Department
from audit.models import AuditLog
from leaves.models import LeaveRequest

pytestmark = pytest.mark.django_db


def make(user, leave_type, start, end, status, reason=""):
    return LeaveRequest.objects.create(
        user=user, leave_type=leave_type, from_date=start, to_date=end,
        status=status, reason=reason,
    )


@pytest.fixture
def data(employee, employee2, leave_type):
    make(employee, leave_type, "2030-01-07", "2030-01-09", "APPROVED")     # 3 days, Jan
    make(employee, leave_type, "2030-03-04", "2030-03-05", "APPROVED")     # 2 days, Mar
    make(employee2, leave_type, "2030-03-11", "2030-03-11", "PENDING")
    make(employee2, leave_type, "2030-04-01", "2030-04-01", "REJECTED")
    make(employee2, leave_type, "2029-12-03", "2029-12-03", "APPROVED")    # other year


def test_analytics_is_hr_only(emp_api, mgr_api, hr_api):
    assert emp_api.get("/api/analytics/summary/").status_code == 403
    assert mgr_api.get("/api/analytics/summary/").status_code == 403
    assert hr_api.get("/api/analytics/summary/").status_code == 200


def test_analytics_numbers(hr_api, data, dept):
    r = hr_api.get("/api/analytics/summary/?year=2030")
    assert r.status_code == 200
    assert r.data["year"] == 2030
    assert r.data["totals"] == {
        "requests": 4, "pending": 1, "approved": 2, "rejected": 1,
        "cancelled": 0, "approved_days": 5,
    }
    months = {m["month"]: m["days"] for m in r.data["by_month"]}
    assert months[1] == 3 and months[3] == 2 and months[2] == 0 and len(months) == 12
    assert r.data["by_leave_type"] == [{"name": "Casual", "days": 5}]
    assert r.data["by_department"] == [{"name": "Engineering", "days": 5}]
    assert r.data["pending_all_years"] == 1


def test_analytics_unassigned_department(hr_api, employee2, leave_type):
    make(employee2, leave_type, "2030-03-11", "2030-03-11", "APPROVED")
    r = hr_api.get("/api/analytics/summary/?year=2030")
    assert r.data["by_department"] == [{"name": "Unassigned", "days": 1}]


def test_analytics_on_leave_today(hr_api, employee, leave_type):
    today = datetime.date.today()
    make(employee, leave_type, today, today, "APPROVED")
    assert hr_api.get("/api/analytics/summary/").data["on_leave_today"] == 1


@pytest.mark.parametrize("year", ["abc", "1999", "2101"])
def test_analytics_rejects_bad_year(hr_api, year):
    assert hr_api.get(f"/api/analytics/summary/?year={year}").status_code == 400


def read_csv(response):
    return list(csv.reader(io.StringIO(response.content.decode())))


def test_export_is_hr_only(emp_api, mgr_api, hr_api):
    assert emp_api.get("/api/leaves/export/").status_code == 403
    assert mgr_api.get("/api/leaves/export/").status_code == 403
    assert hr_api.get("/api/leaves/export/").status_code == 200


def test_export_csv_content_and_filters(hr_api, data):
    r = hr_api.get("/api/leaves/export/")
    assert r["Content-Type"].startswith("text/csv")
    assert "attachment" in r["Content-Disposition"]
    rows = read_csv(r)
    assert rows[0][:3] == ["ID", "Employee", "Department"]
    assert len(rows) == 1 + 5
    assert rows[1][1] == "emp2" or rows[1][1] == "emp"

    approved = read_csv(hr_api.get("/api/leaves/export/?status=approved"))
    assert len(approved) == 1 + 3
    ranged = read_csv(hr_api.get("/api/leaves/export/?date_from=2030-01-01&date_to=2030-03-31"))
    assert len(ranged) == 1 + 3
    assert hr_api.get("/api/leaves/export/?date_from=nonsense").status_code == 400


def test_export_blocks_spreadsheet_formulas(hr_api, employee, leave_type):
    make(employee, leave_type, "2030-03-04", "2030-03-04", "PENDING", "=HYPERLINK(\"http://x\")")
    rows = read_csv(hr_api.get("/api/leaves/export/"))
    assert rows[1][9] == "'=HYPERLINK(\"http://x\")"


def test_export_is_audit_logged(hr_api, data):
    hr_api.get("/api/leaves/export/?status=APPROVED")
    log = AuditLog.objects.get(action="EXPORT")
    assert log.changes["rows"] == 3
    assert log.changes["filters"] == {"status": "APPROVED"}


def test_export_includes_department(hr_api, employee, leave_type):
    employee.department = Department.objects.create(name="Finance")
    employee.save()
    make(employee, leave_type, "2030-03-04", "2030-03-04", "PENDING")
    assert read_csv(hr_api.get("/api/leaves/export/"))[1][2] == "Finance"
