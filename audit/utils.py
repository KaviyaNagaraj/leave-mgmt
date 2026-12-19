from .models import AuditLog


def get_client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_action(request, action, instance, changes=None):
    user = getattr(request, "user", None)
    if user is not None and not user.is_authenticated:
        user = None
    return AuditLog.objects.create(
        user=user,
        action=action,
        model=instance.__class__.__name__,
        object_id=str(instance.pk),
        changes=changes or {},
        ip_address=get_client_ip(request),
    )
