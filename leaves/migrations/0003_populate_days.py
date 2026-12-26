from django.db import migrations


def fill_days(apps, schema_editor):
    """Requests made before holidays existed keep the days that were deducted from balances."""
    LeaveRequest = apps.get_model("leaves", "LeaveRequest")
    for leave in LeaveRequest.objects.filter(days=0):
        leave.days = (leave.to_date - leave.from_date).days + 1
        leave.save(update_fields=["days"])


class Migration(migrations.Migration):

    dependencies = [
        ("leaves", "0002_holiday_leaverequest_days"),
    ]

    operations = [
        migrations.RunPython(fill_days, migrations.RunPython.noop),
    ]
