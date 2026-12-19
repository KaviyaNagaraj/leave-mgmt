from .utils import log_action

SENSITIVE = {"password"}


def _snapshot(source, fields):
    return {
        f: str(getattr(source, f, None)) for f in fields if f not in SENSITIVE
    }


class AuditMixin:
    """Writes an AuditLog row for every create / update / delete in a ViewSet."""

    def perform_create(self, serializer):
        instance = serializer.save()
        log_action(
            self.request, "CREATE", instance,
            {"new": _snapshot(instance, serializer.validated_data.keys())},
        )

    def perform_update(self, serializer):
        fields = list(serializer.validated_data.keys())
        old = _snapshot(serializer.instance, fields)
        instance = serializer.save()
        log_action(
            self.request, "UPDATE", instance,
            {"old": old, "new": _snapshot(instance, fields)},
        )

    def perform_destroy(self, instance):
        pk = instance.pk
        snap = str(instance)
        instance.delete()
        instance.pk = pk  # keep id for the log entry
        log_action(self.request, "DELETE", instance, {"deleted": snap})
