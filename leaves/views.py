from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import User
from accounts.permissions import IsHROrReadOnly, IsManagerOrHR
from audit.mixins import AuditMixin
from audit.utils import log_action

from .models import LeaveBalance, LeaveRequest, LeaveType
from .serializers import (
    LeaveBalanceSerializer,
    LeaveRequestSerializer,
    LeaveTypeSerializer,
)
from .services import approve_leave, cancel_leave, reject_leave


def scope_by_role(qs, user, owner_field="user"):
    """HR sees all, manager sees self + direct reports, employee sees self."""
    if user.role == User.Role.HR:
        return qs
    if user.role == User.Role.MANAGER:
        return qs.filter(
            Q(**{owner_field: user}) | Q(**{f"{owner_field}__manager": user})
        )
    return qs.filter(**{owner_field: user})


class LeaveTypeViewSet(AuditMixin, viewsets.ModelViewSet):
    """Leave types (Casual, Sick...). Read: everyone. Write: HR only."""

    queryset = LeaveType.objects.all().order_by("name")
    serializer_class = LeaveTypeSerializer
    permission_classes = [IsHROrReadOnly]


class LeaveBalanceViewSet(AuditMixin, viewsets.ModelViewSet):
    """Leave balances. Read is role-scoped; HR can adjust balances."""

    serializer_class = LeaveBalanceSerializer
    permission_classes = [IsHROrReadOnly]

    def get_queryset(self):
        qs = LeaveBalance.objects.select_related("user", "leave_type").order_by("id")
        return scope_by_role(qs, self.request.user)


@extend_schema(
    parameters=[OpenApiParameter("status", str, description="PENDING / APPROVED / ...")]
)
class LeaveRequestViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Apply for leave and move requests through the approval workflow."""

    serializer_class = LeaveRequestSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.action in ("approve", "reject"):
            return [IsManagerOrHR()]
        return super().get_permissions()

    def get_queryset(self):
        qs = LeaveRequest.objects.select_related("user", "leave_type", "approved_by")
        qs = scope_by_role(qs, self.request.user)
        status = self.request.query_params.get("status")
        if status:
            qs = qs.filter(status=status.upper())
        return qs

    def perform_create(self, serializer):
        leave = serializer.save(user=self.request.user)
        log_action(
            self.request, "CREATE", leave,
            {"leave_type": leave.leave_type.name, "from": str(leave.from_date),
             "to": str(leave.to_date), "days": leave.days},
        )

    def _transition(self, request, service, verb):
        leave = self.get_object()
        old = leave.status
        leave = service(leave, request.user)
        log_action(request, verb, leave, {"status": [old, leave.status]})
        return Response(self.get_serializer(leave).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """Approve a pending leave (manager of the employee, or HR). Deducts balance."""
        return self._transition(request, approve_leave, "APPROVE")

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """Reject a pending leave."""
        return self._transition(request, reject_leave, "REJECT")

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Cancel your own pending leave."""
        return self._transition(request, cancel_leave, "CANCEL")
