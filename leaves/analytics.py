from django.db.models import Count, Sum
from django.db.models.functions import ExtractMonth
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsHR

from .models import LeaveRequest


class AnalyticsSummaryView(APIView):
    """Leave statistics for HR. Leave is counted in the year/month in which it starts."""

    permission_classes = [IsHR]

    @extend_schema(
        parameters=[OpenApiParameter("year", int, description="Defaults to the current year")],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request):
        raw = request.query_params.get("year")
        try:
            year = int(raw) if raw else timezone.localdate().year
        except ValueError:
            raise ValidationError("year must be a number.")
        if not 2000 <= year <= 2100:
            raise ValidationError("year must be between 2000 and 2100.")

        in_year = LeaveRequest.objects.filter(from_date__year=year)
        counts = {
            row["status"]: row["n"]
            for row in in_year.values("status").annotate(n=Count("id"))
        }
        approved = in_year.filter(status=LeaveRequest.Status.APPROVED)

        month_days = {
            row["m"]: row["days"] or 0
            for row in approved.annotate(m=ExtractMonth("from_date"))
            .values("m")
            .annotate(days=Sum("days"))
        }
        by_type = [
            {"name": row["leave_type__name"], "days": row["days"] or 0}
            for row in approved.values("leave_type__name")
            .annotate(days=Sum("days"))
            .order_by("-days")
        ]
        by_department = [
            {"name": row["user__department__name"] or "Unassigned", "days": row["days"] or 0}
            for row in approved.values("user__department__name")
            .annotate(days=Sum("days"))
            .order_by("-days")
        ]

        today = timezone.localdate()
        on_leave_today = (
            LeaveRequest.objects.filter(
                status=LeaveRequest.Status.APPROVED, from_date__lte=today, to_date__gte=today
            )
            .values("user")
            .distinct()
            .count()
        )

        return Response({
            "year": year,
            "totals": {
                "requests": sum(counts.values()),
                "pending": counts.get(LeaveRequest.Status.PENDING, 0),
                "approved": counts.get(LeaveRequest.Status.APPROVED, 0),
                "rejected": counts.get(LeaveRequest.Status.REJECTED, 0),
                "cancelled": counts.get(LeaveRequest.Status.CANCELLED, 0),
                "approved_days": sum(month_days.values()),
            },
            "pending_all_years": LeaveRequest.objects.filter(
                status=LeaveRequest.Status.PENDING
            ).count(),
            "on_leave_today": on_leave_today,
            "by_month": [{"month": m, "days": month_days.get(m, 0)} for m in range(1, 13)],
            "by_leave_type": by_type,
            "by_department": by_department,
        })
