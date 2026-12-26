from django.urls import path
from rest_framework.routers import DefaultRouter

from .analytics import AnalyticsSummaryView
from .views import (
    HolidayViewSet,
    LeaveBalanceViewSet,
    LeaveRequestViewSet,
    LeaveTypeViewSet,
)

router = DefaultRouter()
router.register("leave-types", LeaveTypeViewSet, basename="leavetype")
router.register("leave-balances", LeaveBalanceViewSet, basename="leavebalance")
router.register("holidays", HolidayViewSet, basename="holiday")
router.register("leaves", LeaveRequestViewSet, basename="leave")
urlpatterns = router.urls + [
    path("analytics/summary/", AnalyticsSummaryView.as_view(), name="analytics-summary"),
]
