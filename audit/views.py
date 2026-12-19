from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import viewsets

from accounts.permissions import IsHR

from .models import AuditLog
from .serializers import AuditLogSerializer


@extend_schema(
    parameters=[
        OpenApiParameter("user", int, description="Filter by user id"),
        OpenApiParameter("action", str, description="e.g. CREATE, APPROVE"),
        OpenApiParameter("model", str, description="e.g. LeaveRequest"),
        OpenApiParameter("date_from", str, description="YYYY-MM-DD"),
        OpenApiParameter("date_to", str, description="YYYY-MM-DD"),
    ]
)
class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only audit trail. HR only."""

    serializer_class = AuditLogSerializer
    permission_classes = [IsHR]

    def get_queryset(self):
        qs = AuditLog.objects.select_related("user")
        p = self.request.query_params
        if p.get("user"):
            qs = qs.filter(user_id=p["user"])
        if p.get("action"):
            qs = qs.filter(action__iexact=p["action"])
        if p.get("model"):
            qs = qs.filter(model__iexact=p["model"])
        if p.get("date_from"):
            qs = qs.filter(timestamp__date__gte=p["date_from"])
        if p.get("date_to"):
            qs = qs.filter(timestamp__date__lte=p["date_to"])
        return qs
