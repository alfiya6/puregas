from django.db import models
from django.conf import settings


class Product(models.Model):
    """
    Basic product catalog entry (LPG, cylinders, services).
    Matches the 'products' logical table.
    """

    id = models.BigAutoField(primary_key=True)
    sku = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    unit_of_measure = models.CharField(max_length=20)
    brand_scope = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        help_text="MacedonGas / Puregas / BOTH",
    )
    product_type = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        help_text="e.g. LPG, IndustrialGas, Service",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products"

    def __str__(self) -> str:
        return f"{self.sku} - {self.name}"


class PriceList(models.Model):
    """
    Price list header, e.g. 'Default Macedon', 'Puregas Industrial A'.
    """

    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=255)
    currency = models.CharField(max_length=10)
    valid_from = models.DateField(blank=True, null=True)
    valid_to = models.DateField(blank=True, null=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "price_lists"

    def __str__(self) -> str:
        return self.name


class PriceListItem(models.Model):
    """
    Price list line item linking a price list to a product with a unit price.
    """

    id = models.BigAutoField(primary_key=True)
    price_list = models.ForeignKey(
        PriceList,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="price_list_items",
    )
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    min_qty = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )
    max_qty = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )

    class Meta:
        db_table = "price_list_items"
        unique_together = ("price_list", "product", "min_qty", "max_qty")

    def __str__(self) -> str:
        return f"{self.price_list.name} - {self.product.sku} @ {self.unit_price}"


from accounts.models import PortalAccount  # noqa: E402  (late import to avoid cycle)


class AccountPriceOverride(models.Model):
    """
    Account-specific override price for a given product.
    """

    id = models.BigAutoField(primary_key=True)
    account = models.ForeignKey(
        "accounts.PortalAccount",
        on_delete=models.CASCADE,
        related_name="price_overrides",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="account_overrides",
    )
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = "account_price_overrides"
        unique_together = ("account", "product")

    def __str__(self) -> str:
        return f"{self.account.display_name} - {self.product.sku} @ {self.unit_price}"


class Order(models.Model):
    """
    Portal order header, mapped to orders table in the spec.
    """

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Submitted"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        DELIVERED = "DELIVERED", "Delivered"
        CANCELLED = "CANCELLED", "Cancelled"

    class PaymentStatus(models.TextChoices):
        PAID = "PAID", "Paid"
        UNPAID = "UNPAID", "Unpaid"
        PARTIAL = "PARTIAL", "Partial"

    class SyncStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SUCCESS = "SUCCESS", "Success"
        FAILED = "FAILED", "Failed"

    class PaymentMethod(models.TextChoices):
        CARD = "CARD", "Card"
        ACCOUNT_TERMS = "ACCOUNT_TERMS", "Account terms"
        CASH = "CASH", "Cash"

    id = models.BigAutoField(primary_key=True)
    portal_order_number = models.CharField(max_length=50, unique=True)

    account = models.ForeignKey(
        "accounts.PortalAccount",
        on_delete=models.CASCADE,
        related_name="orders",
    )
    created_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_orders",
    )

    customer_name_snapshot = models.CharField(max_length=255)
    company_name_snapshot = models.CharField(max_length=255, blank=True, null=True)

    order_date = models.DateField()
    required_delivery_date = models.DateField(blank=True, null=True)

    delivery_site = models.ForeignKey(
        "customers.CustomerSite",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )
    delivery_address = models.ForeignKey(
        "customers.CustomerAddress",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )

    special_instructions = models.TextField(blank=True, null=True)

    status = models.CharField(
        max_length=32, choices=Status.choices, default=Status.DRAFT
    )
    payment_status = models.CharField(
        max_length=32,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
    )

    internal_notes = models.TextField(blank=True, null=True)
    approval_details = models.TextField(blank=True, null=True)

    assigned_staff = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_orders",
    )
    dispatch_notes = models.TextField(blank=True, null=True)

    external_system = models.CharField(max_length=50, blank=True, null=True)
    external_order_id = models.CharField(max_length=100, blank=True, null=True)

    cost_total = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )
    margin_total = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )
    total_amount = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )

    delivered_at = models.DateTimeField(blank=True, null=True)

    sync_status = models.CharField(
        max_length=16, choices=SyncStatus.choices, default=SyncStatus.PENDING
    )
    last_synced_at = models.DateTimeField(blank=True, null=True)

    payment_method = models.CharField(
        max_length=32,
        choices=PaymentMethod.choices,
        blank=True,
        null=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "orders"

    def __str__(self) -> str:
        return self.portal_order_number


class OrderItem(models.Model):
    """
    Order line items, mapped to order_items.
    """

    id = models.BigAutoField(primary_key=True)
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items",
    )
    sku = models.CharField(max_length=100, blank=True, null=True)
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)
    full_qty = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )
    empty_qty = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )
    extra_data = models.JSONField(blank=True, null=True)

    class Meta:
        db_table = "order_items"

    def __str__(self) -> str:
        return f"{self.order.portal_order_number} - {self.description}"


class OrderAttachment(models.Model):
    """
    Files attached to an order, mapped to order_attachments.
    """

    id = models.BigAutoField(primary_key=True)
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    file_name = models.CharField(max_length=255)
    file_type = models.CharField(max_length=100)
    storage_path = models.CharField(max_length=500)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_attachments",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    is_pod = models.BooleanField(default=False)
    synced_to_zoho = models.BooleanField(default=False)

    class Meta:
        db_table = "order_attachments"

    def __str__(self) -> str:
        return f"{self.file_name} ({self.order.portal_order_number})"

