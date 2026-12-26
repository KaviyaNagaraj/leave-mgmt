import csv
import re
from calendar import monthrange
from datetime import date

from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import User
from accounts.permissions import IsHR, IsHROrReadOnly, IsManagerOrHR
from audit.mixins import AuditMixin
from audit.utils import log_action, log_event

from .models import Holiday, LeaveBalance, LeaveRequest, LeaveType
from .serializers import (
    HolidaySerializer,
    LeaveBalanceSerializer,
    LeaveRequestSerializer,
    LeaveTypeSerializer,
)
from .services import approve_leave, cancel_leave, reject_leave
from .team import ACTIVE, conflict_rows, find_conflicts, visible_user_ids
from .workdays import MAX_RANGE_DAYS, day_breakdown

MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def _date_param(value, name):
    try:
        parsed = parse_date(value or "")
    except ValueError:
        parsed = None
    if not parsed:
        raise ValidationError(f"{name} is required in YYYY-MM-DD format.")
    return parsed


def _csv_safe(value):
    """Stop spreadsheet apps from running cells that start with = + - @ as formulas."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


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


class HolidayViewSet(AuditMixin, viewsets.ModelViewSet):
    """Public holidays that are not counted as leave days. Read: everyone. Write: HR."""

    serializer_class = HolidaySerializer
    permission_classes = [IsHROrReadOnly]

    def get_queryset(self):
        qs = Holiday.objects.all()
        year = self.request.query_params.get("year")
        if year and year.isdigit():
            qs = qs.filter(date__year=int(year))
        return qs


@extend_schema_view(
    list=extend_schema(
        parameters=[OpenApiParameter("status", str, description="PENDING / APPROVED / ...")]
    )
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
        if self.action in ("approve", "reject", "conflicts"):
            return [IsManagerOrHR()]
        if self.action == "export":
            return [IsHR()]
        return super().get_permissions()

    def get_queryset(self):
        qs = LeaveRequest.objects.select_related(
            "user__department", "leave_type", "approved_by"
        )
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

    @extend_schema(
        parameters=[
            OpenApiParameter("from_date", str, required=True, description="YYYY-MM-DD"),
            OpenApiParameter("to_date", str, required=True, description="YYYY-MM-DD"),
        ],
        responses=OpenApiTypes.OBJECT,
    )
    @action(detail=False, methods=["get"])
    def preview(self, request):
        """Working days for a date range (weekends and holidays skipped) plus team clashes."""
        start = _date_param(request.query_params.get("from_date"), "from_date")
        end = _date_param(request.query_params.get("to_date"), "to_date")
        if start > end:
            raise ValidationError("from_date must be on or before to_date.")
        if (end - start).days > MAX_RANGE_DAYS:
            raise ValidationError("A single request cannot be longer than a year.")
        days, skipped = day_breakdown(start, end)
        return Response({
            "days": days,
            "skipped": skipped,
            "team_conflicts": conflict_rows(find_conflicts(request.user, start, end)),
        })

    @extend_schema(
        parameters=[OpenApiParameter("month", str, description="YYYY-MM, default: this month")],
        responses=OpenApiTypes.OBJECT,
    )
    @action(detail=False, methods=["get"])
    def calendar(self, request):
        """Who is on leave in a month (your team; HR sees everyone), plus public holidays."""
        raw = request.query_params.get("month") or timezone.localdate().strftime("%Y-%m")
        match = MONTH_RE.match(raw)
        if not match or not 1900 <= int(match.group(1)) <= 2200:
            raise ValidationError("month must look like 2027-03.")
        year, month = int(match.group(1)), int(match.group(2))
        first = date(year, month, 1)
        last = date(year, month, monthrange(year, month)[1])

        qs = LeaveRequest.objects.filter(
            status__in=ACTIVE, from_date__lte=last, to_date__gte=first
        ).select_related("user", "leave_type")
        ids = visible_user_ids(request.user)
        if ids is not None:
            qs = qs.filter(user_id__in=ids)

        return Response({
            "month": f"{year}-{month:02d}",
            "holidays": [
                {"date": h.date.isoformat(), "name": h.name}
                for h in Holiday.objects.filter(date__range=(first, last))
            ],
            "leaves": [
                {
                    "id": lv.pk,
                    "user": lv.user_id,
                    "username": lv.user.username,
                    "leave_type": lv.leave_type.name,
                    "from_date": lv.from_date.isoformat(),
                    "to_date": lv.to_date.isoformat(),
                    "days": lv.days,
                    "status": lv.status,
                }
                for lv in qs.order_by("from_date", "user__username")
            ],
        })

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["get"])
    def conflicts(self, request, pk=None):
        """Teammates (same manager) whose leave overlaps this request. Warning only."""
        leave = self.get_object()
        rows = conflict_rows(
            find_conflicts(leave.user, leave.from_date, leave.to_date, exclude_id=leave.pk)
        )
        return Response({"count": len(rows), "conflicts": rows})

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str, description="Leave starts on/after (YYYY-MM-DD)"),
            OpenApiParameter("date_to", str, description="Leave starts on/before (YYYY-MM-DD)"),
            OpenApiParameter("status", str, description="PENDING / APPROVED / ..."),
        ],
        responses={(200, "text/csv"): OpenApiTypes.STR},
    )
    @action(detail=False, methods=["get"])
    def export(self, request):
        """Download leave requests as CSV (HR only). The export itself is audit-logged."""
        qs = self.get_queryset()
        params = request.query_params
        if params.get("date_from"):
            qs = qs.filter(from_date__gte=_date_param(params["date_from"], "date_from"))
        if params.get("date_to"):
            qs = qs.filter(from_date__lte=_date_param(params["date_to"], "date_to"))
        qs = qs.order_by("from_date", "id")

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="leave_requests.csv"'
        writer = csv.writer(response)
        writer.writerow([
            "ID", "Employee", "Department", "Leave type", "From", "To", "Working days",
            "Status", "Decided by", "Reason", "Applied on",
        ])
        count = 0
        for lv in qs:
            writer.writerow([
                lv.pk,
                _csv_safe(lv.user.username),
                _csv_safe(lv.user.department.name if lv.user.department else ""),
                _csv_safe(lv.leave_type.name),
                lv.from_date,
                lv.to_date,
                lv.days,
                lv.status,
                _csv_safe(lv.approved_by.username if lv.approved_by else ""),
                _csv_safe(lv.reason),
                lv.created_at.date(),
            ])
            count += 1
        log_event(
            request, "EXPORT", "LeaveRequest", "*",
            {"rows": count, "filters": {k: v for k, v in params.items()}},
        )
        return response
