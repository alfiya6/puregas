from django.db import models

from accounts.models import PortalAccount, PortalUser
from orders.models import Product


class CustomerSite(models.Model):
    """
    Site/location for an account (mainly Industrial), maps to customer_sites.
    """

    id = models.BigAutoField(primary_key=True)
    account = models.ForeignKey(
        PortalAccount,
        on_delete=models.CASCADE,
        related_name="sites",
    )
    site_name = models.CharField(max_length=255)
    internal_ref = models.CharField(max_length=100, blank=True, null=True)
    sap_address_code = models.CharField(max_length=100, blank=True, null=True)
    trackabout_location_id = models.CharField(max_length=100, blank=True, null=True)
    allow_ordering = models.BooleanField(default=True)
    driver_notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "customer_sites"

    def __str__(self) -> str:
        return f"{self.site_name} ({self.account.display_name})"


class CustomerAddress(models.Model):
    """
    Address for an account and optional site, maps to customer_addresses.
    """

    class SiteType(models.TextChoices):
        BILLING = "BILLING", "Billing"
        SHIPPING = "SHIPPING", "Shipping"
        BOTH = "BOTH", "Both"

    class Status(models.TextChoices):
        PENDING_APPROVAL = "PENDING_APPROVAL", "Pending approval"
        ACTIVE = "ACTIVE", "Active"
        REJECTED = "REJECTED", "Rejected"

    id = models.BigAutoField(primary_key=True)

    account = models.ForeignKey(
        PortalAccount,
        on_delete=models.CASCADE,
        related_name="addresses",
    )
    site = models.ForeignKey(
        CustomerSite,
        on_delete=models.CASCADE,
        related_name="addresses",
        blank=True,
        null=True,
    )

    address_label = models.CharField(max_length=100, blank=True, null=True)
    address_line1 = models.CharField(max_length=255)
    address_line2 = models.CharField(max_length=255, blank=True, null=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    country = models.CharField(max_length=100)
    postcode = models.CharField(max_length=20)

    contact_person = models.CharField(max_length=150, blank=True, null=True)
    contact_phone = models.CharField(max_length=50, blank=True, null=True)
    contact_email = models.EmailField(blank=True, null=True)

    site_type = models.CharField(
        max_length=20, choices=SiteType.choices, default=SiteType.BOTH
    )

    delivery_instructions = models.TextField(blank=True, null=True)
    bottle_location = models.CharField(max_length=255, blank=True, null=True)
    has_dog = models.BooleanField(blank=True, null=True)

    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING_APPROVAL,
    )
    zoho_address_id = models.CharField(max_length=100, blank=True, null=True)
    google_place_id = models.CharField(max_length=255, blank=True, null=True)

    created_by_user = models.ForeignKey(
        PortalUser,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="created_addresses",
    )
    approved_by_user = models.ForeignKey(
        PortalUser,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="approved_addresses",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    approved_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = "customer_addresses"

    def __str__(self) -> str:
        return f"{self.address_label or self.address_line1} ({self.account.display_name})"


class CustomerAsset(models.Model):
    """
    Customer asset record (cylinders/equipment), maps to customer_assets.
    """

    id = models.BigAutoField(primary_key=True)

    account = models.ForeignKey(
        PortalAccount,
        on_delete=models.CASCADE,
        related_name="assets",
    )
    site = models.ForeignKey(
        CustomerSite,
        on_delete=models.CASCADE,
        related_name="assets",
        blank=True,
        null=True,
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        related_name="customer_assets",
        blank=True,
        null=True,
    )
    asset_type = models.CharField(max_length=100)
    external_asset_id = models.CharField(max_length=100, blank=True, null=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "customer_assets"

    def __str__(self) -> str:
        return f"{self.asset_type} x {self.quantity} for {self.account.display_name}"


