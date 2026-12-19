from rest_framework.routers import DefaultRouter

from .views import LeaveBalanceViewSet, LeaveRequestViewSet, LeaveTypeViewSet

router = DefaultRouter()
router.register("leave-types", LeaveTypeViewSet, basename="leavetype")
router.register("leave-balances", LeaveBalanceViewSet, basename="leavebalance")
router.register("leaves", LeaveRequestViewSet, basename="leave")
urlpatterns = router.urls
