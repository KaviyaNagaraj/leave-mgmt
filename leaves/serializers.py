from rest_framework import serializers

from .models import Holiday, LeaveBalance, LeaveRequest, LeaveType
from .services import get_balance
from .workdays import MAX_RANGE_DAYS, day_breakdown


class HolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = Holiday
        fields = ["id", "date", "name"]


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
        if (end - start).days > MAX_RANGE_DAYS:
            raise serializers.ValidationError("A single request cannot be longer than a year.")
        days, _ = day_breakdown(start, end)
        if days == 0:
            raise serializers.ValidationError(
                "The selected dates fall only on weekends or public holidays."
            )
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
        if days > get_balance(user, attrs["leave_type"]).remaining:
            raise serializers.ValidationError("Insufficient leave balance.")
        return attrs
