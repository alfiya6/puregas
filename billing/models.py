from django.db import models


class Invoice(models.Model):
    """
    Billing invoice record, mapped to invoices table.
    """

    id = models.BigAutoField(primary_key=True)
    account = models.ForeignKey(
        "accounts.PortalAccount",
        on_delete=models.CASCADE,
        related_name="invoices",
    )
    external_system = models.CharField(
        max_length=50,
        help_text="ZOHO_BOOKS or SAP_B1",
    )
    external_invoice_id = models.CharField(max_length=100)
    invoice_number = models.CharField(max_length=100)
    invoice_date = models.DateField()
    due_date = models.DateField(blank=True, null=True)
    currency = models.CharField(max_length=10)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    balance_due = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=20,
        help_text="OPEN, PAID, PARTIAL, OVERDUE",
    )
    pdf_storage_path = models.CharField(max_length=500, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_reminder_sent_at = models.DateTimeField(blank=True, null=True)
    reminder_count = models.IntegerField(default=0)

    class Meta:
        db_table = "invoices"

    def __str__(self) -> str:
        return self.invoice_number


class RentalStatement(models.Model):
    """
    Rental statement metadata, mapped to rental_statements.
    """

    id = models.BigAutoField(primary_key=True)
    account = models.ForeignKey(
        "accounts.PortalAccount",
        on_delete=models.CASCADE,
        related_name="rental_statements",
    )
    source_system = models.CharField(
        max_length=50,
        help_text="SAP_B1 or TRACKABOUT",
    )
    period_start = models.DateField()
    period_end = models.DateField()
    external_id = models.CharField(max_length=100, blank=True, null=True)
    pdf_storage_path = models.CharField(max_length=500, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rental_statements"

    def __str__(self) -> str:
        return f"{self.account.display_name} {self.period_start} - {self.period_end}"


class Payment(models.Model):
    """
    Payment record for invoices and card gateway responses, mapped to payments.
    """

    id = models.BigAutoField(primary_key=True)
    account = models.ForeignKey(
        "accounts.PortalAccount",
        on_delete=models.CASCADE,
        related_name="payments",
    )
    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.SET_NULL,
        related_name="payments",
        blank=True,
        null=True,
    )
    source_system = models.CharField(
        max_length=50,
        help_text="ZOHO_BOOKS or PAYMENT_GATEWAY",
    )
    payment_ref = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=10)
    payment_date = models.DateTimeField()
    method = models.CharField(max_length=50, blank=True, null=True)
    status = models.CharField(
        max_length=20,
        help_text="PENDING, SUCCESS, FAILED",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    payment_link_url = models.CharField(max_length=500, blank=True, null=True)
    return_url = models.CharField(max_length=500, blank=True, null=True)

    class Meta:
        db_table = "payments"

    def __str__(self) -> str:
        return f"{self.payment_ref} - {self.amount} {self.currency}"

