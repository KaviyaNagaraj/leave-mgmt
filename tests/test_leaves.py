import datetime

import pytest

from tests.helpers import client_for

from leaves.models import LeaveBalance, LeaveRequest

pytestmark = pytest.mark.django_db


def test_employee_can_apply(emp_api, apply_leave, employee):
    r = apply_leave(emp_api)
    assert r.status_code == 201
    # 10-12 Jan 2030 is Thu-Sat: the Saturday is not counted
    assert r.data["status"] == "PENDING" and r.data["days"] == 2
    assert r.data["user"] == employee.id


def test_invalid_date_range(emp_api, apply_leave):
    assert apply_leave(emp_api, "2030-02-10", "2030-02-01").status_code == 400


def test_overlap_rejected(emp_api, apply_leave):
    assert apply_leave(emp_api).status_code == 201
    assert apply_leave(emp_api, "2030-01-12", "2030-01-14").status_code == 400


def test_overlap_allowed_after_cancel(emp_api, apply_leave):
    r = apply_leave(emp_api)
    emp_api.post(f"/api/leaves/{r.data['id']}/cancel/")
    assert apply_leave(emp_api).status_code == 201


def test_insufficient_balance(emp_api, apply_leave):
    r = apply_leave(emp_api, "2030-03-01", "2030-03-20")  # 20 days > 12
    assert r.status_code == 400


def test_user_field_cannot_be_spoofed(emp_api, apply_leave, hr, employee):
    r = apply_leave(emp_api, user=hr.id, status="APPROVED")
    assert r.status_code == 201
    assert r.data["user"] == employee.id and r.data["status"] == "PENDING"


def test_visibility_scoping(emp_api, mgr_api, other_mgr_api, hr_api, employee2,
                            apply_leave, leave_type):
    apply_leave(emp_api)
    apply_leave(client_for(employee2), "2030-05-01", "2030-05-02")
    assert emp_api.get("/api/leaves/").data["count"] == 1
    assert mgr_api.get("/api/leaves/").data["count"] == 1      # only his team
    assert other_mgr_api.get("/api/leaves/").data["count"] == 1
    assert hr_api.get("/api/leaves/").data["count"] == 2
    assert hr_api.get("/api/leaves/?status=approved").data["count"] == 0


def test_employee_cannot_view_others_leave(emp_api, employee2, leave_type):
    other = LeaveRequest.objects.create(
        user=employee2, leave_type=leave_type, from_date="2030-06-01", to_date="2030-06-02"
    )
    assert emp_api.get(f"/api/leaves/{other.id}/").status_code == 404


def test_manager_approves_and_balance_deducted(emp_api, mgr_api, apply_leave, employee,
                                               leave_type, manager):
    lid = apply_leave(emp_api).data["id"]
    r = mgr_api.post(f"/api/leaves/{lid}/approve/")
    assert r.status_code == 200 and r.data["status"] == "APPROVED"
    assert r.data["approved_by"] == manager.id
    bal = LeaveBalance.objects.get(user=employee, leave_type=leave_type)
    assert bal.remaining == 10


def test_approve_twice_fails(emp_api, mgr_api, apply_leave):
    lid = apply_leave(emp_api).data["id"]
    mgr_api.post(f"/api/leaves/{lid}/approve/")
    assert mgr_api.post(f"/api/leaves/{lid}/approve/").status_code == 400


def test_employee_cannot_approve(emp_api, apply_leave):
    lid = apply_leave(emp_api).data["id"]
    assert emp_api.post(f"/api/leaves/{lid}/approve/").status_code == 403
    assert emp_api.post(f"/api/leaves/{lid}/reject/").status_code == 403


def test_other_manager_cannot_approve(emp_api, other_mgr_api, apply_leave):
    lid = apply_leave(emp_api).data["id"]
    assert other_mgr_api.post(f"/api/leaves/{lid}/approve/").status_code == 404


def test_hr_can_approve_any(emp_api, hr_api, apply_leave):
    lid = apply_leave(emp_api).data["id"]
    assert hr_api.post(f"/api/leaves/{lid}/approve/").status_code == 200


def test_manager_cannot_approve_own_leave(mgr_api, apply_leave):
    lid = apply_leave(mgr_api).data["id"]
    assert mgr_api.post(f"/api/leaves/{lid}/approve/").status_code == 403


def test_reject_does_not_deduct(emp_api, mgr_api, apply_leave, employee, leave_type):
    lid = apply_leave(emp_api).data["id"]
    r = mgr_api.post(f"/api/leaves/{lid}/reject/")
    assert r.data["status"] == "REJECTED"
    assert LeaveBalance.objects.get(user=employee, leave_type=leave_type).remaining == 12
    assert mgr_api.post(f"/api/leaves/{lid}/reject/").status_code == 400


def test_approval_fails_if_balance_used_up(emp_api, mgr_api, apply_leave, employee, leave_type):
    a = apply_leave(emp_api, "2030-01-01", "2030-01-10").data["id"]
    LeaveRequest.objects.filter(pk=a).update(status="PENDING")
    # second request created directly to bypass serializer balance check
    b = LeaveRequest.objects.create(
        user=employee, leave_type=leave_type, from_date="2030-02-01", to_date="2030-02-10"
    )
    assert mgr_api.post(f"/api/leaves/{a}/approve/").status_code == 200
    assert mgr_api.post(f"/api/leaves/{b.id}/approve/").status_code == 400


def test_cancel_own_pending(emp_api, apply_leave):
    lid = apply_leave(emp_api).data["id"]
    r = emp_api.post(f"/api/leaves/{lid}/cancel/")
    assert r.status_code == 200 and r.data["status"] == "CANCELLED"


def test_cannot_cancel_approved(emp_api, mgr_api, apply_leave):
    lid = apply_leave(emp_api).data["id"]
    mgr_api.post(f"/api/leaves/{lid}/approve/")
    assert emp_api.post(f"/api/leaves/{lid}/cancel/").status_code == 400


def test_cannot_cancel_someone_elses(emp_api, hr_api, apply_leave):
    lid = apply_leave(emp_api).data["id"]
    assert hr_api.post(f"/api/leaves/{lid}/cancel/").status_code == 403


def test_leave_types_rbac(emp_api, hr_api, leave_type):
    assert emp_api.get("/api/leave-types/").status_code == 200
    assert emp_api.post("/api/leave-types/", {"name": "Sick", "yearly_quota": 5}).status_code == 403
    r = hr_api.post("/api/leave-types/", {"name": "Sick", "yearly_quota": 5})
    assert r.status_code == 201
    assert hr_api.patch(f"/api/leave-types/{r.data['id']}/", {"yearly_quota": 8}).status_code == 200
    assert hr_api.delete(f"/api/leave-types/{r.data['id']}/").status_code == 204


def test_balances_scoped_and_hr_editable(emp_api, mgr_api, hr_api, apply_leave, employee):
    apply_leave(emp_api)  # creates balance row lazily
    assert emp_api.get("/api/leave-balances/").data["count"] == 1
    assert mgr_api.get("/api/leave-balances/").data["count"] == 1
    bid = hr_api.get("/api/leave-balances/").data["results"][0]["id"]
    assert emp_api.patch(f"/api/leave-balances/{bid}/", {"remaining": "99"}).status_code == 403
    assert hr_api.patch(f"/api/leave-balances/{bid}/", {"remaining": "20"}).status_code == 200


def test_model_str_and_days(employee, leave_type):
    d = datetime.date(2030, 1, 1)
    lr = LeaveRequest.objects.create(
        user=employee, leave_type=leave_type, from_date=d, to_date=d
    )
    assert lr.days == 1 and "emp" in str(lr) and str(leave_type) == "Casual"
    assert "Casual" in str(LeaveBalance.objects.create(user=employee, leave_type=leave_type,
                                                       remaining=1))
