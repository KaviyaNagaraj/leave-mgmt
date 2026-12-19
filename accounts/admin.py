from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Department, User

admin.site.register(Department)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("Leave app", {"fields": ("role", "department", "manager")}),
    )
    list_display = ("username", "email", "role", "department", "manager")
