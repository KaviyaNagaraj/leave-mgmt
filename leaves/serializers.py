from rest_framework import serializers

from .models import LeaveBalance, LeaveRequest, LeaveType
from .services import get_balance


class LeaveTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeaveType
        fields = ["id", "name", "yearly_quota"]


class LeaveBalanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeaveBalance
        fields = ["id", "user", "leave_type", "remaining"]


class LeaveRequestSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    days = serializers.IntegerField(read_only=True)

    class Meta:
        model = LeaveRequest
        fields = [
            "id", "user", "username", "leave_type", "from_date", "to_date",
            "days", "reason", "status", "approved_by", "created_at",
        ]
        read_only_fields = ["user", "status", "approved_by", "created_at"]

    def validate(self, attrs):
        start, end = attrs["from_date"], attrs["to_date"]
        if start > end:
            raise serializers.ValidationError("from_date must be on or before to_date.")
        user = self.context["request"].user
        overlap = LeaveRequest.objects.filter(
            user=user,
            status__in=[LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED],
            from_date__lte=end,
            to_date__gte=start,
        ).exists()
        if overlap:
            raise serializers.ValidationError(
                "These dates overlap with another pending/approved leave."
            )
        days = (end - start).days + 1
        if days > get_balance(user, attrs["leave_type"]).remaining:
            raise serializers.ValidationError("Insufficient leave balance.")
        return attrs
