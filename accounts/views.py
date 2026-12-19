from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from audit.mixins import AuditMixin

from .models import Department, User
from .permissions import IsHR, IsHROrReadOnly, IsManagerOrHR
from .serializers import DepartmentSerializer, UserSerializer


class DepartmentViewSet(AuditMixin, viewsets.ModelViewSet):
    """Departments. Everyone can read, only HR can create/update/delete."""

    queryset = Department.objects.all().order_by("name")
    serializer_class = DepartmentSerializer
    permission_classes = [IsHROrReadOnly]


class UserViewSet(AuditMixin, viewsets.ModelViewSet):
    """User management (HR only), plus `me` and `team` helpers."""

    queryset = User.objects.all().order_by("id")
    serializer_class = UserSerializer
    permission_classes = [IsHR]

    def get_permissions(self):
        if self.action == "me":
            return [IsAuthenticated()]
        if self.action == "team":
            return [IsManagerOrHR()]
        return super().get_permissions()

    @action(detail=False, methods=["get"])
    def me(self, request):
        """Current logged-in user's profile."""
        return Response(UserSerializer(request.user).data)

    @action(detail=False, methods=["get"], pagination_class=None)
    def team(self, request):
        """Direct reports of the logged-in manager (HR sees everyone)."""
        qs = (
            User.objects.all()
            if request.user.role == User.Role.HR
            else request.user.team.all()
        )
        return Response(UserSerializer(qs.order_by("id"), many=True).data)
