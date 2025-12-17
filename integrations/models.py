from django.db import models


class IntegrationConfig(models.Model):
    """
    Configuration for an external integration endpoint, mapped to integration_configs.
    Secrets (API keys, passwords) should live in environment/secret store, not here.
    """

    class SystemType(models.TextChoices):
        ZOHO_CRM = "ZOHO_CRM", "Zoho CRM"
        ZOHO_BOOKS = "ZOHO_BOOKS", "Zoho Books"
        SAP_B1 = "SAP_B1", "SAP Business One"
        TRACKABOUT = "TRACKABOUT", "TrackAbout"

    class Environment(models.TextChoices):
        DEV = "DEV", "Development"
        TEST = "TEST", "Test"
        PROD = "PROD", "Production"

    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=255)
    system_type = models.CharField(max_length=20, choices=SystemType.choices)
    environment = models.CharField(max_length=10, choices=Environment.choices)
    is_enabled = models.BooleanField(default=True)
    base_url = models.CharField(max_length=500, blank=True, null=True)
    extra_config = models.JSONField(blank=True, null=True)

    class Meta:
        db_table = "integration_configs"
        unique_together = ("system_type", "environment", "name")

    def __str__(self) -> str:
        return f"{self.name} ({self.system_type} - {self.environment})"


class PortalSettings(models.Model):
    """
    Simple portal-wide settings (branding, timezone, language, email/SMS).
    We will typically only have a single row.
    """

    id = models.BigAutoField(primary_key=True)
    branding_name = models.CharField(max_length=255, blank=True, null=True)
    default_timezone = models.CharField(max_length=100, blank=True, null=True)
    default_language = models.CharField(max_length=20, blank=True, null=True)
    support_email = models.EmailField(blank=True, null=True)
    sms_sender_id = models.CharField(max_length=50, blank=True, null=True)

    class Meta:
        db_table = "portal_settings"

    def __str__(self) -> str:
        return self.branding_name or "Portal Settings"

