from django.db import models
from django.conf import settings


class AuditLog(models.Model):
    """
    Generic audit log entry for tracking changes and important actions.
    Maps to audit_logs table in the spec.
    """

    id = models.BigAutoField(primary_key=True)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
        help_text="Actor user or null for system actions",
    )
    account = models.ForeignKey(
        "accounts.PortalAccount",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    entity_type = models.CharField(
        max_length=50,
        help_text="Entity type e.g. ORDER, ACCOUNT, USER, PRICE",
    )
    entity_id = models.CharField(
        max_length=100,
        help_text="ID of the affected record",
    )
    action = models.CharField(
        max_length=50,
        help_text="e.g. CREATE, UPDATE, DELETE, STATUS_CHANGE",
    )
    change_data = models.JSONField(blank=True, null=True)
    ip_address = models.CharField(max_length=100, blank=True, null=True)
    user_agent = models.CharField(max_length=500, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "audit_logs"
        indexes = [
            models.Index(fields=["entity_type", "entity_id"]),
            models.Index(fields=["account"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.entity_type} {self.entity_id} - {self.action}"

