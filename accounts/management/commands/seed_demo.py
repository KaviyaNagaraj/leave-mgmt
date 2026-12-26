from datetime import date

from django.core.management.base import BaseCommand

from accounts.models import Department, User
from leaves.models import Holiday, LeaveType

PASSWORD = "Pass@1234"

# Fixed-date national holidays (HR can add festival dates in the app).
HOLIDAYS = [
    (1, 1, "New Year's Day"),
    (1, 26, "Republic Day"),
    (5, 1, "May Day"),
    (8, 15, "Independence Day"),
    (10, 2, "Gandhi Jayanti"),
    (12, 25, "Christmas"),
]


class Command(BaseCommand):
    help = "Create demo departments, leave types and users (idempotent)."

    def handle(self, *args, **options):
        dept, _ = Department.objects.get_or_create(name="Engineering")
        for name, quota in (("Casual", 12), ("Sick", 10), ("Earned", 15)):
            LeaveType.objects.get_or_create(name=name, defaults={"yearly_quota": quota})

        for year in (2026, 2027):
            for month, day, name in HOLIDAYS:
                Holiday.objects.get_or_create(
                    date=date(year, month, day), defaults={"name": name}
                )

        def make(username, role, manager=None):
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "role": role, "department": dept, "manager": manager,
                    "email": f"{username}@example.com",
                },
            )
            if created:
                user.set_password(PASSWORD)
                user.save()
            return user

        make("hr", User.Role.HR)
        mgr = make("manager", User.Role.MANAGER)
        make("employee1", User.Role.EMPLOYEE, mgr)
        make("employee2", User.Role.EMPLOYEE, mgr)
        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready. Users: hr, manager, employee1, employee2 / password: {PASSWORD}"
        ))
