import pytest

from audit.models import AuditLog

pytestmark = pytest.mark.django_db


def test_apply_and_approve_are_logged(emp_api, mgr_api, apply_leave, employee, manager):
    lid = apply_leave(emp_api).data["id"]
    mgr_api.post(f"/api/leaves/{lid}/approve/", REMOTE_ADDR="10.0.0.5")
    create = AuditLog.objects.get(action="CREATE", model="LeaveRequest")
    approve = AuditLog.objects.get(action="APPROVE")
    assert create.user == employee and create.object_id == str(lid)
    assert approve.user == manager
    assert approve.changes["status"] == ["PENDING", "APPROVED"]
    assert approve.ip_address == "10.0.0.5"


def test_reject_and_cancel_logged(emp_api, mgr_api, apply_leave):
    a = apply_leave(emp_api).data["id"]
    mgr_api.post(f"/api/leaves/{a}/reject/")
    b = apply_leave(emp_api).data["id"]
    emp_api.post(f"/api/leaves/{b}/cancel/")
    assert AuditLog.objects.filter(action__in=["REJECT", "CANCEL"]).count() == 2


def test_crud_on_resources_logged_without_password(hr_api):
    r = hr_api.post("/api/users/", {"username": "z", "password": "Pass@1234"})
    uid = r.data["id"]
    hr_api.patch(f"/api/users/{uid}/", {"first_name": "Z"})
    hr_api.delete(f"/api/users/{uid}/")
    logs = AuditLog.objects.filter(model="User", object_id=str(uid))
    assert set(logs.values_list("action", flat=True)) == {"CREATE", "UPDATE", "DELETE"}
    assert "password" not in str(logs.get(action="CREATE").changes)
    upd = logs.get(action="UPDATE")
    assert upd.changes["new"]["first_name"] == "Z"


def test_audit_endpoint_hr_only(emp_api, mgr_api, hr_api, apply_leave):
    apply_leave(emp_api)
    assert emp_api.get("/api/audit-logs/").status_code == 403
    assert mgr_api.get("/api/audit-logs/").status_code == 403
    assert hr_api.get("/api/audit-logs/").status_code == 200


def test_audit_filters(emp_api, mgr_api, hr_api, apply_leave, employee):
    lid = apply_leave(emp_api).data["id"]
    mgr_api.post(f"/api/leaves/{lid}/approve/")
    assert hr_api.get("/api/audit-logs/?action=approve").data["count"] == 1
    assert hr_api.get(f"/api/audit-logs/?user={employee.id}").data["count"] == 1
    assert hr_api.get("/api/audit-logs/?model=LeaveRequest").data["count"] == 2
    assert hr_api.get("/api/audit-logs/?date_from=2000-01-01&date_to=2999-01-01").data["count"] == 2
    assert hr_api.get("/api/audit-logs/?date_from=2999-01-01").data["count"] == 0


def test_audit_is_read_only(hr_api, emp_api, apply_leave):
    apply_leave(emp_api)
    log = AuditLog.objects.first()
    assert hr_api.delete(f"/api/audit-logs/{log.id}/").status_code == 405
    assert hr_api.post("/api/audit-logs/", {}).status_code == 405


def test_forwarded_ip_and_str(emp_api, leave_type):
    emp_api.post(
        "/api/leaves/",
        {"leave_type": leave_type.id, "from_date": "2030-01-10", "to_date": "2030-01-11"},
        HTTP_X_FORWARDED_FOR="1.2.3.4, 5.6.7.8",
    )
    log = AuditLog.objects.get(action="CREATE")
    assert log.ip_address == "1.2.3.4" and "CREATE" in str(log)


def test_log_action_without_request():
    from audit.utils import get_client_ip
    assert get_client_ip(None) is None


def test_swagger_and_health(client):
    assert client.get("/api/schema/").status_code == 200
    assert client.get("/api/docs/").status_code == 200
    assert client.get("/").json() == {"status": "ok"}
