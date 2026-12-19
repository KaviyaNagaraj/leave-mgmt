from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

from accounts.models import User

from .models import LeaveBalance, LeaveRequest


def get_balance(user, leave_type, lock=False):
    """Return the balance row, creating it from the yearly quota if missing."""
    LeaveBalance.objects.get_or_create(
        user=user, leave_type=leave_type,
        defaults={"remaining": leave_type.yearly_quota},
    )
    qs = LeaveBalance.objects.filter(user=user, leave_type=leave_type)
    if lock:
        qs = qs.select_for_update()
    return qs.get()


def ensure_can_decide(actor, leave):
    if leave.user_id == actor.id:
        raise PermissionDenied("You cannot approve or reject your own leave.")
    is_hr = actor.role == User.Role.HR
    is_manager = actor.role == User.Role.MANAGER and leave.user.manager_id == actor.id
    if not (is_hr or is_manager):
        raise PermissionDenied("You are not allowed to decide this leave.")


@transaction.atomic
def approve_leave(leave, actor):
    leave = LeaveRequest.objects.select_for_update().select_related("user").get(pk=leave.pk)
    ensure_can_decide(actor, leave)
    if leave.status != LeaveRequest.Status.PENDING:
        raise ValidationError("Only pending requests can be approved.")
    balance = get_balance(leave.user, leave.leave_type, lock=True)
    if leave.days > balance.remaining:
        raise ValidationError("Employee has insufficient leave balance.")
    balance.remaining -= leave.days
    balance.save()
    leave.status = LeaveRequest.Status.APPROVED
    leave.approved_by = actor
    leave.save()
    return leave


@transaction.atomic
def reject_leave(leave, actor):
    leave = LeaveRequest.objects.select_for_update().select_related("user").get(pk=leave.pk)
    ensure_can_decide(actor, leave)
    if leave.status != LeaveRequest.Status.PENDING:
        raise ValidationError("Only pending requests can be rejected.")
    leave.status = LeaveRequest.Status.REJECTED
    leave.approved_by = actor
    leave.save()
    return leave


@transaction.atomic
def cancel_leave(leave, actor):
    leave = LeaveRequest.objects.select_for_update().get(pk=leave.pk)
    if leave.user_id != actor.id:
        raise PermissionDenied("You can only cancel your own leave.")
    if leave.status != LeaveRequest.Status.PENDING:
        raise ValidationError("Only pending requests can be cancelled.")
    leave.status = LeaveRequest.Status.CANCELLED
    leave.save()
    return leave
