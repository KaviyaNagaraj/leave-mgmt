import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from accounts.models import Department, User

pytestmark = pytest.mark.django_db


def test_login_returns_jwt_and_me_works(employee):
    c = APIClient()
    r = c.post("/api/auth/login/", {"username": "emp", "password": "Pass@1234"})
    assert r.status_code == 200 and "access" in r.data
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    me = c.get("/api/users/me/")
    assert me.status_code == 200 and me.data["username"] == "emp"


def test_login_wrong_password(employee):
    r = APIClient().post("/api/auth/login/", {"username": "emp", "password": "bad"})
    assert r.status_code == 401


def test_unauthenticated_denied():
    assert APIClient().get("/api/leaves/").status_code == 401
    assert APIClient().get("/api/users/").status_code == 401


def test_employee_cannot_manage_users(emp_api):
    assert emp_api.get("/api/users/").status_code == 403
    r = emp_api.post("/api/users/", {"username": "x", "password": "Pass@1234"})
    assert r.status_code == 403


def test_manager_cannot_manage_users(mgr_api):
    assert mgr_api.get("/api/users/").status_code == 403


def test_hr_user_crud(hr_api, manager):
    r = hr_api.post(
        "/api/users/",
        {"username": "newbie", "password": "Pass@1234", "role": "EMPLOYEE",
         "manager": manager.id},
        format="json",
    )
    assert r.status_code == 201 and "password" not in r.data
    uid = r.data["id"]
    assert User.objects.get(pk=uid).check_password("Pass@1234")
    r = hr_api.patch(f"/api/users/{uid}/", {"first_name": "Ravi", "password": "NewPass@123"})
    assert r.status_code == 200
    assert User.objects.get(pk=uid).check_password("NewPass@123")
    assert hr_api.delete(f"/api/users/{uid}/").status_code == 204


def test_hr_create_user_requires_password(hr_api):
    r = hr_api.post("/api/users/", {"username": "nopass"})
    assert r.status_code == 400


def test_team_endpoint(mgr_api, emp_api, hr_api, employee):
    r = mgr_api.get("/api/users/team/")
    assert [u["username"] for u in r.data] == ["emp"]
    assert len(hr_api.get("/api/users/team/").data) >= 3
    assert emp_api.get("/api/users/team/").status_code == 403


def test_departments_read_all_write_hr(emp_api, hr_api):
    assert emp_api.post("/api/departments/", {"name": "HR"}).status_code == 403
    assert hr_api.post("/api/departments/", {"name": "HR"}).status_code == 201
    assert emp_api.get("/api/departments/").status_code == 200


def test_superuser_becomes_hr():
    u = User.objects.create_superuser("root", "r@x.com", "Pass@1234")
    assert u.role == User.Role.HR


def test_str_methods(employee, dept):
    assert "emp" in str(employee) and str(dept) == "Engineering"


def test_seed_demo_is_idempotent():
    call_command("seed_demo")
    call_command("seed_demo")
    assert User.objects.filter(username__in=["hr", "manager", "employee1"]).count() == 3
    assert Department.objects.filter(name="Engineering").count() == 1
