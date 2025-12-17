from django.db import models
from django.contrib.auth.models import (
    AbstractBaseUser,
    PermissionsMixin,
    BaseUserManager,
)
from django.utils import timezone


class PortalUserManager(BaseUserManager):
    """Custom manager for PortalUser using email as the unique identifier."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            # Django requires some password; you can enforce non-empty in forms/APIs
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_admin", True)
        extra_fields.setdefault("admin_role", "SUPER_ADMIN")

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(email, password, **extra_fields)


class PortalUser(AbstractBaseUser, PermissionsMixin):
    """
    Portal user model aligned with the portal_users table in the spec.
    Uses email as the login field.
    """

    id = models.BigAutoField(primary_key=True)
    email = models.EmailField(unique=True)

    # Override password column name to match spec (password_hash)
    password = models.CharField(max_length=128, db_column="password_hash")

    first_name = models.CharField(max_length=150, blank=True, null=True)
    last_name = models.CharField(max_length=150, blank=True, null=True)

    is_active = models.BooleanField(default=True)

    # Portal admin flag (separate from Django is_staff for clarity)
    is_admin = models.BooleanField(default=False)

    # Required by Django admin/PermissionsMixin
    is_staff = models.BooleanField(default=False)

    admin_brand_scope = models.CharField(
        max_length=20, blank=True, null=True, help_text="PUREGAS / MACEDON / BOTH"
    )
    admin_role = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        help_text="e.g. SUPER_ADMIN, OPS_ADMIN, SUPPORT_ADMIN",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # Map last_login to last_login_at column name
    last_login = models.DateTimeField(
        blank=True, null=True, db_column="last_login_at", default=timezone.now
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = PortalUserManager()

    class Meta:
        db_table = "portal_users"

    def __str__(self) -> str:
        return self.email or str(self.id)


class PortalAccount(models.Model):
    """
    Customer account record, combining customer master + brand/type + external IDs.
    Maps to the portal_accounts table in the spec.
    """

    class AccountType(models.TextChoices):
        D2C = "D2C", "D2C"
        INDUSTRIAL = "INDUSTRIAL", "Industrial"

    class BrandTheme(models.TextChoices):
        MACEDON_GAS = "MacedonGas", "Macedon Gas"
        PUREGAS = "Puregas", "Puregas"

    id = models.BigAutoField(primary_key=True)

    account_type = models.CharField(
        max_length=20, choices=AccountType.choices
    )
    brand_theme = models.CharField(
        max_length=20, choices=BrandTheme.choices
    )

    customer_name = models.CharField(max_length=255)
    company_name = models.CharField(max_length=255, blank=True, null=True)

    mobile = models.CharField(max_length=50)
    email = models.EmailField()

    # Billing / registration details (used by customer portal + admin portal create)
    billing_name = models.CharField(max_length=255, blank=True, null=True)
    billing_email = models.EmailField(blank=True, null=True)

    consumer_identity_number = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        help_text="Driving licence or other identity number",
    )
    property_relation = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        help_text="e.g. Owner, Tenant, Family",
    )

    # Simple text versions of primary delivery / billing address captured at registration.
    delivery_address_text = models.TextField(blank=True, null=True)
    billing_address_text = models.TextField(blank=True, null=True)
    address_finding_link = models.URLField(
        max_length=500, blank=True, null=True, help_text="Map/address finder URL"
    )

    pdpa_consent = models.BooleanField(default=False)

    notes = models.TextField(blank=True, null=True)

    dog_premises_flag = models.BooleanField(default=False)
    dog_premises_notes = models.TextField(blank=True, null=True)

    zoho_contact_id = models.CharField(max_length=100, blank=True, null=True)
    zoho_books_contact_id = models.CharField(max_length=100, blank=True, null=True)

    sap_card_code = models.CharField(max_length=100, blank=True, null=True)
    trackabout_customer_id = models.CharField(max_length=100, blank=True, null=True)

    display_name = models.CharField(max_length=255)

    is_active = models.BooleanField(default=True)
    is_on_hold = models.BooleanField(default=False)
    on_hold_reason = models.TextField(blank=True, null=True)

    annual_charges_enabled = models.BooleanField(default=False)
    annual_charge_amount = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    approved_at = models.DateTimeField(blank=True, null=True)
    approved_by_user = models.ForeignKey(
        PortalUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_accounts",
    )

    class Meta:
        db_table = "portal_accounts"
        constraints = [
            models.UniqueConstraint(
                fields=["mobile", "email"], name="uniq_portal_account_mobile_email"
            )
        ]

    def __str__(self) -> str:
        return self.display_name


class PortalUserAccountLink(models.Model):
    """
    Many-to-many link between PortalUser and PortalAccount with a role.
    Maps to portal_user_account_links in the spec.
    """

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        ORDERER = "ORDERER", "Orderer"
        ACCOUNTS = "ACCOUNTS", "Accounts"

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        PortalUser,
        on_delete=models.CASCADE,
        related_name="account_links",
    )
    account = models.ForeignKey(
        PortalAccount,
        on_delete=models.CASCADE,
        related_name="user_links",
    )
    role = models.CharField(max_length=50, choices=Role.choices)
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "portal_user_account_links"
        unique_together = ("user", "account", "role")

    def __str__(self) -> str:
        return f"{self.user.email} -> {self.account.display_name} ({self.role})"

