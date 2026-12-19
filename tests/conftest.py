import pytest

from tests.helpers import client_for
from accounts.models import Department, User
from leaves.models import LeaveType


@pytest.fixture
def dept(db):
    return Department.objects.create(name="Engineering")


@pytest.fixture
def leave_type(db):
    return LeaveType.objects.create(name="Casual", yearly_quota=12)


@pytest.fixture
def hr(db):
    return User.objects.create_user("hr", password="Pass@1234", role=User.Role.HR)


@pytest.fixture
def manager(db, dept):
    return User.objects.create_user(
        "mgr", password="Pass@1234", role=User.Role.MANAGER, department=dept
    )


@pytest.fixture
def other_manager(db):
    return User.objects.create_user("mgr2", password="Pass@1234", role=User.Role.MANAGER)


@pytest.fixture
def employee(db, manager, dept):
    return User.objects.create_user(
        "emp", password="Pass@1234", role=User.Role.EMPLOYEE, manager=manager, department=dept
    )


@pytest.fixture
def employee2(db, other_manager):
    return User.objects.create_user(
        "emp2", password="Pass@1234", role=User.Role.EMPLOYEE, manager=other_manager
    )


@pytest.fixture
def emp_api(employee):
    return client_for(employee)


@pytest.fixture
def mgr_api(manager):
    return client_for(manager)


@pytest.fixture
def other_mgr_api(other_manager):
    return client_for(other_manager)


@pytest.fixture
def hr_api(hr):
    return client_for(hr)


@pytest.fixture
def apply_leave(leave_type):
    def _apply(api, start="2030-01-10", end="2030-01-12", **extra):
        payload = {"leave_type": leave_type.id, "from_date": start, "to_date": end,
                   "reason": "trip", **extra}
        return api.post("/api/leaves/", payload, format="json")
    return _apply
