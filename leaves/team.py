"""Who can see whose leave, and which requests clash with each other."""
from accounts.models import User

from .models import LeaveRequest

ACTIVE = [LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED]


def visible_user_ids(user):
    """Users shown on the team calendar. None means everyone (HR)."""
    if user.role == User.Role.HR:
        return None
    if user.role == User.Role.MANAGER:
        ids = set(user.team.values_list("pk", flat=True))
        ids.add(user.pk)
        return ids
    return {user.pk} | peer_ids(user)


def peer_ids(user):
    """Colleagues who share the user's manager, plus the manager."""
    if not user.manager_id:
        return set()
    ids = set(
        User.objects.filter(manager_id=user.manager_id)
        .exclude(pk=user.pk)
        .values_list("pk", flat=True)
    )
    ids.add(user.manager_id)
    return ids


def find_conflicts(user, start, end, exclude_id=None):
    """Pending/approved leaves of the user's peers that overlap start..end."""
    ids = peer_ids(user)
    if not ids:
        return LeaveRequest.objects.none()
    qs = LeaveRequest.objects.filter(
        user_id__in=ids, status__in=ACTIVE, from_date__lte=end, to_date__gte=start
    ).select_related("user")
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    return qs


def conflict_rows(qs):
    return [
        {
            "id": c.pk,
            "username": c.user.username,
            "from_date": c.from_date.isoformat(),
            "to_date": c.to_date.isoformat(),
            "status": c.status,
        }
        for c in qs
    ]
