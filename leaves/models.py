from django.conf import settings
from django.db import models
from django.utils.dateparse import parse_date

from .workdays import count_working_days


class Holiday(models.Model):
    date = models.DateField(unique=True)
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["date"]

    def __str__(self):
        return f"{self.date} {self.name}"


class LeaveType(models.Model):
    name = models.CharField(max_length=50, unique=True)
    yearly_quota = models.PositiveIntegerField(default=12)

    def __str__(self):
        return self.name


class LeaveBalance(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="balances"
    )
    leave_type = models.ForeignKey(LeaveType, on_delete=models.CASCADE)
    remaining = models.DecimalField(max_digits=5, decimal_places=1)

    class Meta:
        unique_together = ("user", "leave_type")

    def __str__(self):
        return f"{self.user} {self.leave_type}: {self.remaining}"


class LeaveRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="leave_requests"
    )
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT)
    from_date = models.DateField()
    to_date = models.DateField()
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="decisions",
    )
    # Working days (weekends and public holidays excluded), fixed when the request is created.
    days = models.PositiveIntegerField(default=0, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def save(self, *args, **kwargs):
        if isinstance(self.from_date, str):
            self.from_date = parse_date(self.from_date)
        if isinstance(self.to_date, str):
            self.to_date = parse_date(self.to_date)
        if not self.days:
            self.days = count_working_days(self.from_date, self.to_date)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user} {self.from_date}→{self.to_date} [{self.status}]"
