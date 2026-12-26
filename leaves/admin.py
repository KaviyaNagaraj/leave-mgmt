from django.contrib import admin

from .models import Holiday, LeaveBalance, LeaveRequest, LeaveType

admin.site.register(LeaveType)
admin.site.register(LeaveBalance)
admin.site.register(LeaveRequest)
admin.site.register(Holiday)
