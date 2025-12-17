from django import forms

from accounts.models import PortalAccount, PortalUser
from integrations.models import IntegrationConfig, PortalSettings
from customers.models import CustomerAddress, CustomerSite
from orders.models import Order, Product, PriceList, PriceListItem, AccountPriceOverride
from billing.models import Payment
from customers.models import CustomerAddress


class BootstrapFormMixin:
    """
    Mixin to apply Bootstrap 5 form classes to Django form widgets.
    Ensures all inputs render with .form-control / .form-select / .form-check-input.
    """

    bootstrap_input_class = "form-control"
    bootstrap_textarea_class = "form-control"
    bootstrap_select_class = "form-select"
    bootstrap_checkbox_class = "form-check-input"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            existing_classes = widget.attrs.get("class", "")

            def add(cls: str) -> str:
                parts = (existing_classes + " " + cls).strip().split()
                # preserve order, remove duplicates
                seen = set()
                ordered = []
                for p in parts:
                    if p not in seen:
                        seen.add(p)
                        ordered.append(p)
                return " ".join(ordered)

            if isinstance(
                widget,
                (
                    forms.TextInput,
                    forms.EmailInput,
                    forms.NumberInput,
                    forms.PasswordInput,
                    forms.DateInput,
                    forms.DateTimeInput,
                    forms.URLInput,
                ),
            ):
                widget.attrs["class"] = add(self.bootstrap_input_class)
            elif isinstance(widget, forms.Textarea):
                widget.attrs["class"] = add(self.bootstrap_textarea_class)
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                widget.attrs["class"] = add(self.bootstrap_select_class)
            elif isinstance(widget, forms.CheckboxInput):
                widget.attrs["class"] = add(self.bootstrap_checkbox_class)


class OrderEditForm(BootstrapFormMixin, forms.ModelForm):
    """
    Admin order edit form for header fields (not line items).
    """

    required_delivery_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    class Meta:
        model = Order
        fields = [
            "required_delivery_date",
            "delivery_site",
            "delivery_address",
            "status",
            "payment_status",
            "special_instructions",
            "internal_notes",
            "dispatch_notes",
        ]


class OrderCreateForm(BootstrapFormMixin, forms.Form):
    """
    Simplified create-order form for D2C LPG admin ordering.
    For now supports a single line item; we can extend to formsets later.
    """

    account = forms.ModelChoiceField(
        queryset=PortalAccount.objects.filter(account_type="D2C", is_active=True),
        label="Customer account",
    )
    delivery_address = forms.ModelChoiceField(
        queryset=CustomerAddress.objects.none(),
        label="Delivery address",
    )
    delivery_site = forms.ModelChoiceField(
        queryset=CustomerSite.objects.none(),
        required=False,
        label="Delivery site (optional)",
    )
    required_delivery_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}),
        label="Required delivery date",
    )

    product = forms.ModelChoiceField(
        queryset=Product.objects.filter(is_active=True),
        label="Product",
    )
    quantity = forms.DecimalField(min_value=0.01, label="Quantity")
    unit_price = forms.DecimalField(min_value=0, label="Unit price", required=False)

    special_instructions = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Special instructions",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # When account is selected, we can limit addresses/sites in the view.
        self.fields["delivery_address"].queryset = CustomerAddress.objects.filter(
            status="ACTIVE"
        )
        self.fields["delivery_site"].queryset = CustomerSite.objects.all()

        # Mark required fields for client-side validation.
        for name in ["account", "delivery_address", "required_delivery_date", "product", "quantity"]:
            if name in self.fields:
                self.fields[name].widget.attrs["data-required"] = "true"


class CustomerForm(BootstrapFormMixin, forms.ModelForm):
    """
    Admin create/edit form for customers (PortalAccount).
    Used when admin creates customers via phone call or back office.
    """

    # Extra helper fields not stored directly on the model
    billing_same_as_email = forms.BooleanField(
        required=False,
        label="Billing email same as consumer email",
    )
    billing_address_same_as_delivery = forms.BooleanField(
        required=False,
        label="Billing address same as delivery address",
    )
    pdpa_consent = forms.BooleanField(
        required=True,
        label="I agree to the PDPA declaration",
    )

    class Meta:
        model = PortalAccount
        fields = [
            "account_type",
            "brand_theme",
            "customer_name",
            "company_name",
            "mobile",
            "email",
             "billing_name",
             "billing_email",
             "consumer_identity_number",
             "property_relation",
             "delivery_address_text",
             "billing_address_text",
             "address_finding_link",
            "notes",
            "dog_premises_flag",
            "dog_premises_notes",
            "annual_charges_enabled",
            "annual_charge_amount",
            "is_active",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Mark key fields as required for client-side validation
        required_fields = [
            "account_type",
            "brand_theme",
            "customer_name",
            "billing_name",
            "email",
            "billing_email",
            "consumer_identity_number",
            "property_relation",
            "delivery_address_text",
            "billing_address_text",
        ]
        for name in required_fields:
            if name in self.fields:
                # Server-side: ensure Django treats these as required
                self.fields[name].required = True
                # Client-side: used by forms.js
                self.fields[name].widget.attrs["data-required"] = "true"

    def clean_consumer_identity_number(self):
        raw = self.cleaned_data.get("consumer_identity_number")
        value = (raw or "").strip()
        if not value:
            raise forms.ValidationError("Driving licence / identity number is required.")
        # Simple format check: at least 6 alphanumeric characters.
        import re

        if not re.fullmatch(r"[A-Za-z0-9\-]{6,}", value):
            raise forms.ValidationError("Enter a valid driving licence / identity number.")
        return value

    def clean(self):
        cleaned = super().clean()

        email = (cleaned.get("email") or "").strip()
        billing_email = (cleaned.get("billing_email") or "").strip()
        billing_same_as_email = cleaned.get("billing_same_as_email")
        if billing_same_as_email:
            # Auto-fill billing email from main email.
            cleaned["billing_email"] = email
        if not cleaned.get("billing_name"):
            self.add_error("billing_name", "Billing name is required.")
        if not cleaned.get("billing_email"):
            self.add_error("billing_email", "Billing email is required.")

        # Delivery / billing address validation + copy
        delivery_address = (cleaned.get("delivery_address_text") or "").strip()
        billing_address = (cleaned.get("billing_address_text") or "").strip()
        if not delivery_address:
            self.add_error("delivery_address_text", "Delivery address cannot be blank.")
        if cleaned.get("billing_address_same_as_delivery"):
            cleaned["billing_address_text"] = delivery_address
            billing_address = delivery_address
        if not billing_address:
            self.add_error("billing_address_text", "Billing address cannot be blank.")

        # Property relation required
        if not (cleaned.get("property_relation") or "").strip():
            self.add_error("property_relation", "Property relation is required.")

        # PDPA declaration must be checked
        if not cleaned.get("pdpa_consent"):
            self.add_error(
                "pdpa_consent",
                "You must accept the PDPA declaration before submitting.",
            )

        return cleaned


class ProductForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "sku",
            "name",
            "description",
            "unit_of_measure",
            "brand_scope",
            "product_type",
            "is_active",
        ]


class PriceListForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = PriceList
        fields = [
            "name",
            "currency",
            "valid_from",
            "valid_to",
            "is_default",
        ]


class PriceListItemForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = PriceListItem
        fields = [
            "price_list",
            "product",
            "unit_price",
            "min_qty",
            "max_qty",
        ]


class AccountPriceOverrideForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = AccountPriceOverride
        fields = [
            "account",
            "product",
            "unit_price",
        ]


class DeliveryScheduleForm(BootstrapFormMixin, forms.ModelForm):
    """
    Simple form for updating required delivery date and dispatch notes.
    """

    required_delivery_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        label="Required delivery date",
    )

    class Meta:
        model = Order
        fields = ["required_delivery_date", "dispatch_notes"]


class PaymentForm(BootstrapFormMixin, forms.ModelForm):
    """
    Admin-side payment capture form (for manual/offline payments).
    """

    payment_date = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
        label="Payment date",
    )

    class Meta:
        model = Payment
        fields = [
            "invoice",
            "amount",
            "currency",
            "payment_date",
            "method",
            "status",
        ]


class AddressApprovalForm(BootstrapFormMixin, forms.Form):
    ACTION_APPROVE = "approve"
    ACTION_REJECT = "reject"

    action = forms.ChoiceField(
        choices=[
            (ACTION_APPROVE, "Approve"),
            (ACTION_REJECT, "Reject"),
        ],
        widget=forms.RadioSelect,
    )
    remarks = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 3}),
        required=False,
        label="Remarks (required for rejection)",
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("action") == self.ACTION_REJECT and not cleaned.get("remarks"):
            self.add_error("remarks", "Remarks are required when rejecting an address.")
        return cleaned


class AdminUserCreateForm(BootstrapFormMixin, forms.ModelForm):
    """
    Form for creating internal admin users.
    """

    password1 = forms.CharField(
        widget=forms.PasswordInput, label="Password", required=True
    )
    password2 = forms.CharField(
        widget=forms.PasswordInput, label="Confirm password", required=True
    )

    class Meta:
        model = PortalUser
        fields = [
            "email",
            "first_name",
            "last_name",
            "is_admin",
            "admin_brand_scope",
            "admin_role",
            "is_active",
        ]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password1") != cleaned.get("password2"):
            self.add_error("password2", "Passwords do not match.")
        return cleaned

    def save(self, commit=True) -> PortalUser:
        password = self.cleaned_data["password1"]
        user = super().save(commit=False)
        user.set_password(password)
        # Ensure staff flag is in sync for admin users
        if user.is_admin:
            user.is_staff = True
        if commit:
            user.save()
        return user


class AdminUserEditForm(BootstrapFormMixin, forms.ModelForm):
    """
    Edit existing admin user (no password change here).
    """

    class Meta:
        model = PortalUser
        fields = [
            "first_name",
            "last_name",
            "is_admin",
            "admin_brand_scope",
            "admin_role",
            "is_active",
        ]


class IntegrationConfigForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = IntegrationConfig
        fields = [
            "name",
            "system_type",
            "environment",
            "is_enabled",
            "base_url",
            "extra_config",
        ]


class PortalSettingsForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = PortalSettings
        fields = [
            "branding_name",
            "default_timezone",
            "default_language",
            "support_email",
            "sms_sender_id",
        ]






