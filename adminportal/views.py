from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.views import View

from auditlog.models import AuditLog
from orders.models import Order
from orders.services import create_order, OrderItemInput, get_effective_unit_price
from integrations.notifications import (
    send_order_cancelled_notification,
    send_order_created_notification,
    send_address_rejected_notification,
    send_admin_user_created_notification,
    send_admin_user_role_changed_notification,
)
from .forms import (
    OrderEditForm,
    OrderCreateForm,
    CustomerForm,
    ProductForm,
    PriceListForm,
    PriceListItemForm,
    AccountPriceOverrideForm,
    DeliveryScheduleForm,
    PaymentForm,
    AddressApprovalForm,
    AdminUserCreateForm,
    AdminUserEditForm,
    IntegrationConfigForm,
    PortalSettingsForm,
)
from accounts.models import PortalAccount, PortalUser
from orders.models import Product, PriceList, PriceListItem, AccountPriceOverride
from billing.models import Invoice, Payment
from customers.models import CustomerAddress
from integrations.zoho_crm_service import upsert_address_in_zoho
from integrations.models import IntegrationConfig, PortalSettings


class AdminLoginView(View):
    """
    Simple email/password login page for the Admin Portal.
    """

    template_name = "adminportal/login.html"

    def get(self, request):
        if request.user.is_authenticated:
            return redirect("admin_dashboard")
        return render(request, self.template_name, {"error": None})

    def post(self, request):
        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")

        error = None
        if not email or not password:
            error = "Email and password are required."
        else:
            user = authenticate(request, username=email, password=password)
            if user is not None and user.is_admin:
                login(request, user)
                return redirect("admin_dashboard")
            else:
                error = "Invalid credentials or you do not have admin access."

        return render(request, self.template_name, {"error": error, "email": email})


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminDashboardView(View):
    """
    Placeholder Admin Dashboard page. We will extend this later with real metrics.
    """

    template_name = "adminportal/dashboard.html"

    def get(self, request):
        return render(
            request,
            self.template_name,
            {
                "active_nav": "dashboard",
                "topbar_title": "Dashboard",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminCustomerListView(View):
    """
    Customer list with filters for type and status.
    """

    template_name = "adminportal/customers_list.html"

    def get(self, request):
        qs = PortalAccount.objects.all().order_by("display_name")

        account_type = request.GET.get("account_type", "")
        if account_type:
            qs = qs.filter(account_type=account_type)

        status = request.GET.get("status", "")
        if status == "active":
            qs = qs.filter(is_active=True, is_on_hold=False)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        elif status == "hold":
            qs = qs.filter(is_on_hold=True)

        search = request.GET.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(display_name__icontains=search)
                | Q(customer_name__icontains=search)
                | Q(company_name__icontains=search)
                | Q(email__icontains=search)
                | Q(mobile__icontains=search)
            )

        context = {
            "rows": qs,
            "account_type": account_type,
            "status": status,
            "search": search,
            "active_nav": "customers",
            "topbar_title": "Customers",
        }
        return render(request, self.template_name, context)


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminCustomerDetailView(View):
    """
    Customer detail page: core info, addresses, and simple history summary.
    """

    template_name = "adminportal/customer_detail.html"

    def get(self, request, pk: int):
        account = get_object_or_404(
            PortalAccount.objects.prefetch_related("addresses"), pk=pk
        )
        orders = account.orders.all().order_by("-created_at")[:5]
        invoices = account.invoices.all().order_by("-invoice_date")[:5]

        context = {
            "account": account,
            "addresses": account.addresses.all(),
            "recent_orders": orders,
            "recent_invoices": invoices,
            "active_nav": "customers",
            "topbar_title": f"Customer — {account.display_name}",
        }
        return render(request, self.template_name, context)


@login_required(login_url="admin_login")
def admin_customer_status_action(request, pk: int, action: str):
    """
    Activate / deactivate / put on hold / remove hold for a customer account.
    """

    account = get_object_or_404(PortalAccount, pk=pk)

    before = {
        "is_active": account.is_active,
        "is_on_hold": account.is_on_hold,
        "on_hold_reason": account.on_hold_reason,
    }

    if action == "activate":
        account.is_active = True
        account.is_on_hold = False
        account.on_hold_reason = ""
    elif action == "deactivate":
        account.is_active = False
    elif action == "hold":
        account.is_on_hold = True
        if not account.on_hold_reason:
            account.on_hold_reason = "Placed on hold by admin."
    elif action == "unhold":
        account.is_on_hold = False
        account.on_hold_reason = ""

    account.save(update_fields=["is_active", "is_on_hold", "on_hold_reason"])

    AuditLog.objects.create(
        user=request.user,
        account=account,
        entity_type="ACCOUNT",
        entity_id=str(account.id),
        action=f"STATUS_{action.upper()}",
        change_data={"before": before, "after": {
            "is_active": account.is_active,
            "is_on_hold": account.is_on_hold,
            "on_hold_reason": account.on_hold_reason,
        }},
        ip_address=request.META.get("REMOTE_ADDR"),
        user_agent=request.META.get("HTTP_USER_AGENT", ""),
    )

    messages.success(request, "Customer status updated.")
    return redirect("admin_customer_detail", pk=account.pk)


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminCustomerCreateView(View):
    """
    Create customer account (D2C or Industrial) from admin side (e.g. phone call).
    """

    template_name = "adminportal/customer_create.html"

    def get(self, request):
        form = CustomerForm()
        return render(
            request,
            self.template_name,
            {"form": form, "active_nav": "customers", "topbar_title": "Create Customer"},
        )

    def post(self, request):
        form = CustomerForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {"form": form, "active_nav": "customers", "topbar_title": "Create Customer"},
            )

        account: PortalAccount = form.save(commit=False)
        # Derive display_name if not set: combine customer + company.
        if not account.display_name:
            if account.company_name:
                account.display_name = f"{account.customer_name} - {account.company_name}"
            else:
                account.display_name = account.customer_name

        account.save()

        AuditLog.objects.create(
            user=request.user,
            account=account,
            entity_type="ACCOUNT",
            entity_id=str(account.id),
            action="CREATE",
            change_data={"created_via": "ADMIN_PORTAL"},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

        messages.success(request, "Customer created successfully.")
        return redirect("admin_customer_detail", pk=account.pk)


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminProductListView(View):
    template_name = "adminportal/products_list.html"

    def get(self, request):
        qs = Product.objects.all().order_by("name")
        search = request.GET.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(sku__icontains=search)
                | Q(description__icontains=search)
            )
        return render(
            request,
            self.template_name,
            {
                "rows": qs,
                "search": search,
                "active_nav": "products_pricing",
                "topbar_title": "Products",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminProductCreateView(View):
    template_name = "adminportal/product_form.html"

    def get(self, request):
        form = ProductForm()
        return render(
            request,
            self.template_name,
            {"form": form, "active_nav": "products_pricing", "topbar_title": "Create Product"},
        )

    def post(self, request):
        form = ProductForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {"form": form, "active_nav": "products_pricing", "topbar_title": "Create Product"},
            )
        product = form.save()
        AuditLog.objects.create(
            user=request.user,
            account=None,
            entity_type="PRODUCT",
            entity_id=str(product.id),
            action="CREATE",
            change_data={"sku": product.sku},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )
        messages.success(request, "Product created successfully.")
        return redirect("admin_products_list")


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminProductEditView(View):
    template_name = "adminportal/product_form.html"

    def get(self, request, pk: int):
        product = get_object_or_404(Product, pk=pk)
        form = ProductForm(instance=product)
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "product": product,
                "active_nav": "products_pricing",
                "topbar_title": "Edit Product",
            },
        )

    def post(self, request, pk: int):
        product = get_object_or_404(Product, pk=pk)
        form = ProductForm(request.POST, instance=product)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "form": form,
                    "product": product,
                    "active_nav": "products_pricing",
                    "topbar_title": "Edit Product",
                },
            )
        form.save()
        AuditLog.objects.create(
            user=request.user,
            account=None,
            entity_type="PRODUCT",
            entity_id=str(product.id),
            action="UPDATE",
            change_data={},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )
        messages.success(request, "Product updated successfully.")
        return redirect("admin_products_list")


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminPriceListListView(View):
    template_name = "adminportal/pricelists_list.html"

    def get(self, request):
        qs = PriceList.objects.all().order_by("name")
        return render(
            request,
            self.template_name,
            {
                "rows": qs,
                "active_nav": "products_pricing",
                "topbar_title": "Global Price Lists",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminPriceListCreateView(View):
    template_name = "adminportal/pricelist_form.html"

    def get(self, request):
        form = PriceListForm()
        return render(
            request,
            self.template_name,
            {"form": form, "active_nav": "products_pricing", "topbar_title": "Create Price List"},
        )

    def post(self, request):
        form = PriceListForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {"form": form, "active_nav": "products_pricing", "topbar_title": "Create Price List"},
            )
        pl = form.save()
        AuditLog.objects.create(
            user=request.user,
            account=None,
            entity_type="PRICELIST",
            entity_id=str(pl.id),
            action="CREATE",
            change_data={"name": pl.name},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )
        messages.success(request, "Price list created successfully.")
        return redirect("admin_pricelists_list")


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminPriceListEditView(View):
    template_name = "adminportal/pricelist_form.html"

    def get(self, request, pk: int):
        pl = get_object_or_404(PriceList, pk=pk)
        form = PriceListForm(instance=pl)
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "pricelist": pl,
                "active_nav": "products_pricing",
                "topbar_title": "Edit Price List",
            },
        )

    def post(self, request, pk: int):
        pl = get_object_or_404(PriceList, pk=pk)
        form = PriceListForm(request.POST, instance=pl)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "form": form,
                    "pricelist": pl,
                    "active_nav": "products_pricing",
                    "topbar_title": "Edit Price List",
                },
            )
        form.save()
        AuditLog.objects.create(
            user=request.user,
            account=None,
            entity_type="PRICELIST",
            entity_id=str(pl.id),
            action="UPDATE",
            change_data={},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )
        messages.success(request, "Price list updated successfully.")
        return redirect("admin_pricelists_list")


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminPriceListItemsView(View):
    """
    Manage items for a single price list (global pricing per product).
    """

    template_name = "adminportal/pricelist_items.html"

    def get(self, request, pk: int):
        pl = get_object_or_404(PriceList, pk=pk)
        form = PriceListItemForm(initial={"price_list": pl})
        items = pl.items.select_related("product").all().order_by("product__name")
        return render(
            request,
            self.template_name,
            {
                "pricelist": pl,
                "form": form,
                "items": items,
                "active_nav": "products_pricing",
                "topbar_title": f"Price List Items — {pl.name}",
            },
        )

    def post(self, request, pk: int):
        pl = get_object_or_404(PriceList, pk=pk)
        form = PriceListItemForm(request.POST)
        items = pl.items.select_related("product").all().order_by("product__name")
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "pricelist": pl,
                    "form": form,
                    "items": items,
                    "active_nav": "products_pricing",
                    "topbar_title": f"Price List Items — {pl.name}",
                },
            )
        pli = form.save()
        AuditLog.objects.create(
            user=request.user,
            account=None,
            entity_type="PRICELIST_ITEM",
            entity_id=str(pli.id),
            action="CREATE",
            change_data={"price_list": pli.price_list_id, "product": pli.product_id},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )
        messages.success(request, "Price list item added successfully.")
        return redirect("admin_pricelist_items", pk=pl.pk)


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminAccountPricingView(View):
    """
    Manage account-specific product prices (overrides).
    """

    template_name = "adminportal/account_pricing.html"

    def get(self, request, account_id: int):
        account = get_object_or_404(PortalAccount, pk=account_id)
        form = AccountPriceOverrideForm(initial={"account": account})
        overrides = (
            AccountPriceOverride.objects.filter(account=account)
            .select_related("product")
            .order_by("product__name")
        )
        return render(
            request,
            self.template_name,
            {
                "account": account,
                "form": form,
                "overrides": overrides,
                "active_nav": "customers",
                "topbar_title": f"Account Pricing — {account.display_name}",
            },
        )

    def post(self, request, account_id: int):
        account = get_object_or_404(PortalAccount, pk=account_id)
        form = AccountPriceOverrideForm(request.POST)
        overrides = (
            AccountPriceOverride.objects.filter(account=account)
            .select_related("product")
            .order_by("product__name")
        )
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "account": account,
                    "form": form,
                    "overrides": overrides,
                    "active_nav": "customers",
                    "topbar_title": f"Account Pricing — {account.display_name}",
                },
            )
        override = form.save()
        AuditLog.objects.create(
            user=request.user,
            account=account,
            entity_type="ACCOUNT_PRICING",
            entity_id=str(override.id),
            action="CREATE",
            change_data={"product": override.product_id},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )
        messages.success(request, "Account-specific price saved.")
        return redirect("admin_account_pricing", account_id=account.pk)


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminApprovalsListView(View):
    """
    List of pending approvals for customer addresses.
    """

    template_name = "adminportal/approvals_list.html"

    def get(self, request):
        qs = (
            CustomerAddress.objects.select_related("account", "site")
            .filter(status="PENDING_APPROVAL")
            .order_by("-created_at")
        )
        return render(
            request,
            self.template_name,
            {
                "rows": qs,
                "active_nav": "approvals",
                "topbar_title": "Approvals",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminAddressApprovalView(View):
    """
    Approve/reject a pending customer address with remarks.
    """

    template_name = "adminportal/address_approval_detail.html"

    def get(self, request, pk: int):
        address = get_object_or_404(
            CustomerAddress.objects.select_related("account", "site"), pk=pk
        )
        form = AddressApprovalForm()
        return render(
            request,
            self.template_name,
            {
                "address": address,
                "form": form,
                "active_nav": "approvals",
                "topbar_title": "Address Approval",
            },
        )

    def post(self, request, pk: int):
        address = get_object_or_404(CustomerAddress, pk=pk)
        form = AddressApprovalForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "address": address,
                    "form": form,
                    "active_nav": "approvals",
                    "topbar_title": "Address Approval",
                },
            )

        action = form.cleaned_data["action"]
        remarks = form.cleaned_data.get("remarks", "")

        before_status = address.status

        if action == AddressApprovalForm.ACTION_APPROVE:
            address.status = "ACTIVE"
            # Push to Zoho CRM (stub) and store returned id if present.
            zoho_id = upsert_address_in_zoho(address)
            address.zoho_address_id = zoho_id
            address.approved_by_user = request.user
            address.approved_at = timezone.now()
            address.save(
                update_fields=["status", "zoho_address_id", "approved_by_user", "approved_at"]
            )

            AuditLog.objects.create(
                user=request.user,
                account=address.account,
                entity_type="ADDRESS",
                entity_id=str(address.id),
                action="APPROVE",
                change_data={
                    "before_status": before_status,
                    "after_status": address.status,
                    "remarks": remarks,
                },
                ip_address=request.META.get("REMOTE_ADDR"),
                user_agent=request.META.get("HTTP_USER_AGENT", ""),
            )

            messages.success(request, "Address approved and synced to Zoho (stub).")
        else:
            address.status = "REJECTED"
            address.save(update_fields=["status"])

            AuditLog.objects.create(
                user=request.user,
                account=address.account,
                entity_type="ADDRESS",
                entity_id=str(address.id),
                action="REJECT",
                change_data={
                    "before_status": before_status,
                    "after_status": address.status,
                    "remarks": remarks,
                },
                ip_address=request.META.get("REMOTE_ADDR"),
                user_agent=request.META.get("HTTP_USER_AGENT", ""),
            )

            # Notify customer/admin (stub).
            send_address_rejected_notification(address, remarks)
            messages.success(request, "Address rejected and customer notified (stub).")

        return redirect("admin_approvals_list")


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminInvoiceListView(View):
    """
    Invoice listing with filters and high-level summary.
    """

    template_name = "adminportal/billing_invoices_list.html"

    def get(self, request):
        qs = Invoice.objects.select_related("account").all().order_by("-invoice_date")

        status = request.GET.get("status", "").strip()
        if status:
            qs = qs.filter(status=status)

        account_id = request.GET.get("account_id")
        if account_id:
            qs = qs.filter(account_id=account_id)

        date_from = request.GET.get("date_from") or None
        date_to = request.GET.get("date_to") or None
        if date_from:
            qs = qs.filter(invoice_date__gte=date_from)
        if date_to:
            qs = qs.filter(invoice_date__lte=date_to)

        from django.db.models import Sum
        summary_all = qs.aggregate(
            total_invoiced=Sum("total_amount"), total_balance=Sum("balance_due")
        )
        overdue_qs = qs.filter(due_date__lt=timezone.now().date()).exclude(
            status__iexact="PAID"
        )
        summary_overdue = overdue_qs.aggregate(overdue_balance=Sum("balance_due"))

        return render(
            request,
            self.template_name,
            {
                "rows": qs,
                "status": status,
                "account_id": account_id or "",
                "date_from": date_from or "",
                "date_to": date_to or "",
                "summary_all": summary_all,
                "summary_overdue": summary_overdue,
                "active_nav": "invoices_payments",
                "topbar_title": "Invoices & Payments",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminInvoiceDetailView(View):
    """
    Invoice detail with payment history.
    """

    template_name = "adminportal/billing_invoice_detail.html"

    def get(self, request, pk: int):
        invoice = get_object_or_404(
            Invoice.objects.select_related("account").prefetch_related("payments"),
            pk=pk,
        )
        payments = invoice.payments.all().order_by("-payment_date")
        from django.db.models import Sum

        total_paid = payments.filter(status__iexact="SUCCESS").aggregate(
            total=Sum("amount")
        )["total"] or 0

        return render(
            request,
            self.template_name,
            {
                "invoice": invoice,
                "payments": payments,
                "total_paid": total_paid,
                "active_nav": "invoices_payments",
                "topbar_title": f"Invoice {invoice.invoice_number}",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminPaymentCreateView(View):
    """
    Capture a manual/offline payment for an invoice.
    """

    template_name = "adminportal/billing_payment_form.html"

    def get(self, request):
        invoice_id = request.GET.get("invoice")
        invoice = get_object_or_404(Invoice, pk=invoice_id) if invoice_id else None
        initial = {}
        if invoice:
            initial = {
                "invoice": invoice,
                "amount": invoice.balance_due,
                "currency": invoice.currency,
            }
        form = PaymentForm(initial=initial)
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "invoice": invoice,
                "active_nav": "invoices_payments",
                "topbar_title": "Record Payment",
            },
        )

    def post(self, request):
        form = PaymentForm(request.POST)
        invoice = None
        if form.data.get("invoice"):
            invoice = get_object_or_404(Invoice, pk=form.data["invoice"])

        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "form": form,
                    "invoice": invoice,
                    "active_nav": "invoices_payments",
                    "topbar_title": "Record Payment",
                },
            )

        payment: Payment = form.save(commit=False)
        if not invoice:
            invoice = payment.invoice
        payment.account = invoice.account
        if not payment.source_system:
            payment.source_system = "MANUAL"
        payment.save()

        before = {"status": invoice.status, "balance_due": str(invoice.balance_due)}
        if payment.status.upper() == "SUCCESS":
            new_balance = max(invoice.balance_due - payment.amount, 0)
            invoice.balance_due = new_balance
            if new_balance <= 0:
                invoice.status = "PAID"
            else:
                invoice.status = "PARTIAL"
            invoice.save(update_fields=["balance_due", "status"])

            AuditLog.objects.create(
                user=request.user,
                account=invoice.account,
                entity_type="INVOICE",
                entity_id=str(invoice.id),
                action="PAYMENT_APPLIED",
                change_data={
                    "before": before,
                    "after": {
                        "status": invoice.status,
                        "balance_due": str(invoice.balance_due),
                    },
                },
                ip_address=request.META.get("REMOTE_ADDR"),
                user_agent=request.META.get("HTTP_USER_AGENT", ""),
            )

        AuditLog.objects.create(
            user=request.user,
            account=invoice.account,
            entity_type="PAYMENT",
            entity_id=str(payment.id),
            action="CREATE",
            change_data={
                "invoice_id": invoice.id,
                "amount": str(payment.amount),
                "status": payment.status,
            },
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

        messages.success(request, "Payment recorded successfully.")
        return redirect("admin_invoice_detail", pk=invoice.pk)


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminDeliveryScheduleListView(View):
    """
    List of orders needing scheduling based on status + required date.
    """

    template_name = "adminportal/delivery_schedules_list.html"

    def get(self, request):
        qs = Order.objects.select_related("account", "delivery_address").filter(
            status__in=[Order.Status.SUBMITTED, Order.Status.IN_PROGRESS],
            delivered_at__isnull=True,
        )

        # Only show orders with a required delivery date (or allow viewing all).
        show_all = request.GET.get("show_all") == "1"
        if not show_all:
            qs = qs.filter(required_delivery_date__isnull=False)

        date_from = request.GET.get("date_from") or None
        date_to = request.GET.get("date_to") or None
        if date_from:
            qs = qs.filter(required_delivery_date__gte=date_from)
        if date_to:
            qs = qs.filter(required_delivery_date__lte=date_to)

        return render(
            request,
            self.template_name,
            {
                "rows": qs.order_by("required_delivery_date", "portal_order_number"),
                "date_from": date_from or "",
                "date_to": date_to or "",
                "show_all": show_all,
                "active_nav": "delivery_schedules",
                "topbar_title": "Delivery Schedules",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminDeliveryScheduleDetailView(View):
    """
    View/update delivery schedule (date + driver notes) and see POD attachments.
    """

    template_name = "adminportal/delivery_schedule_detail.html"

    def get(self, request, pk: int):
        order = get_object_or_404(
            Order.objects.select_related(
                "account", "delivery_address", "delivery_site"
            ).prefetch_related("attachments"),
            pk=pk,
        )
        form = DeliveryScheduleForm(instance=order)
        pod_attachments = order.attachments.filter(is_pod=True)
        return render(
            request,
            self.template_name,
            {
                "order": order,
                "form": form,
                "pod_attachments": pod_attachments,
                "active_nav": "delivery_schedules",
                "topbar_title": f"Delivery Schedule — {order.portal_order_number}",
            },
        )

    def post(self, request, pk: int):
        order = get_object_or_404(Order, pk=pk)
        form = DeliveryScheduleForm(request.POST, instance=order)
        pod_attachments = order.attachments.filter(is_pod=True)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "order": order,
                    "form": form,
                    "pod_attachments": pod_attachments,
                    "active_nav": "delivery_schedules",
                    "topbar_title": f"Delivery Schedule — {order.portal_order_number}",
                },
            )

        before = {
            "required_delivery_date": order.required_delivery_date,
            "dispatch_notes": order.dispatch_notes,
        }
        order = form.save()
        AuditLog.objects.create(
            user=request.user,
            account=order.account,
            entity_type="ORDER",
            entity_id=str(order.id),
            action="UPDATE_DELIVERY",
            change_data={
                "before": before,
                "after": {
                    "required_delivery_date": order.required_delivery_date,
                    "dispatch_notes": order.dispatch_notes,
                },
            },
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

        messages.success(request, "Delivery schedule updated.")
        return redirect("admin_delivery_schedule_detail", pk=order.pk)


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminOrderListView(View):
    """
    Admin order list with basic filters/search and pagination.
    This will be extended later to support all SRS rules.
    """

    template_name = "adminportal/orders_list.html"

    def get(self, request):
        qs = Order.objects.select_related("account", "delivery_address").order_by(
            "-created_at"
        )

        # Search by order id, customer name, address
        search = request.GET.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(portal_order_number__icontains=search)
                | Q(customer_name_snapshot__icontains=search)
                | Q(delivery_address__address_line1__icontains=search)
            )

        # Status filter
        status = request.GET.get("status", "").strip()
        if status:
            qs = qs.filter(status=status)

        # Payment status filter
        payment_status = request.GET.get("payment_status", "").strip()
        if payment_status:
            qs = qs.filter(payment_status=payment_status)

        # Date range filter
        date_from = request.GET.get("date_from") or None
        date_to = request.GET.get("date_to") or None
        if date_from:
            qs = qs.filter(order_date__gte=date_from)
        if date_to:
            qs = qs.filter(order_date__lte=date_to)

        context = {
            "rows": qs,
            "search": search,
            "status": status,
            "payment_status": payment_status,
            "date_from": date_from or "",
            "date_to": date_to or "",
            "active_nav": "orders",
            "topbar_title": "Orders",
        }
        return render(request, self.template_name, context)


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminOrderDetailView(View):
    """
    Read-only order detail view with header, line items, and notes.
    """

    template_name = "adminportal/order_detail.html"

    def get(self, request, pk: int):
        order = get_object_or_404(
            Order.objects.select_related(
                "account", "delivery_address", "delivery_site"
            ).prefetch_related("items"),
            pk=pk,
        )
        can_edit = order.status not in [
            Order.Status.DELIVERED,
            Order.Status.CANCELLED,
        ]
        context = {
            "order": order,
            "items": order.items.all(),
            "can_edit": can_edit,
            "active_nav": "orders",
            "topbar_title": f"Order {order.portal_order_number}",
        }
        return render(request, self.template_name, context)


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminOrderEditView(View):
    """
    Edit header fields of an order while it is not delivered/cancelled.
    """

    template_name = "adminportal/order_edit.html"

    def dispatch(self, request, pk: int, *args, **kwargs):
        self.order = get_object_or_404(Order, pk=pk)
        if self.order.status in [Order.Status.DELIVERED, Order.Status.CANCELLED]:
            messages.error(
                request, "Delivered or cancelled orders cannot be edited."
            )
            return redirect("admin_order_detail", pk=self.order.pk)
        return super().dispatch(request, pk, *args, **kwargs)

    def get(self, request, pk: int):
        form = OrderEditForm(instance=self.order)
        return render(
            request,
            self.template_name,
            {
                "order": self.order,
                "form": form,
                "active_nav": "orders",
                "topbar_title": f"Edit Order {self.order.portal_order_number}",
            },
        )

    def post(self, request, pk: int):
        form = OrderEditForm(request.POST, instance=self.order)
        if form.is_valid():
            before = {
                "required_delivery_date": self.order.required_delivery_date,
                "delivery_site_id": self.order.delivery_site_id,
                "delivery_address_id": self.order.delivery_address_id,
                "status": self.order.status,
                "payment_status": self.order.payment_status,
            }
            order = form.save()

            AuditLog.objects.create(
                user=request.user,
                account=order.account,
                entity_type="ORDER",
                entity_id=str(order.id),
                action="UPDATE",
                change_data={
                    "before": before,
                    "after": {
                        "required_delivery_date": order.required_delivery_date,
                        "delivery_site_id": order.delivery_site_id,
                        "delivery_address_id": order.delivery_address_id,
                        "status": order.status,
                        "payment_status": order.payment_status,
                    },
                },
                ip_address=request.META.get("REMOTE_ADDR"),
                user_agent=request.META.get("HTTP_USER_AGENT", ""),
            )

            messages.success(request, "Order updated successfully.")
            return redirect("admin_order_detail", pk=order.pk)

        return render(
            request,
            self.template_name,
            {
                "order": self.order,
                "form": form,
                "active_nav": "orders",
                "topbar_title": f"Edit Order {self.order.portal_order_number}",
            },
        )


@login_required(login_url="admin_login")
def admin_order_cancel_view(request, pk: int):
    """
    Cancel an order (status -> CANCELLED) before it is delivered.
    """

    order = get_object_or_404(Order, pk=pk)
    if order.status in [Order.Status.DELIVERED, Order.Status.CANCELLED]:
        messages.error(request, "Delivered or cancelled orders cannot be cancelled.")
        return redirect("admin_order_detail", pk=order.pk)

    previous_status = order.status
    order.status = Order.Status.CANCELLED
    order.save(update_fields=["status"])

    AuditLog.objects.create(
        user=request.user,
        account=order.account,
        entity_type="ORDER",
        entity_id=str(order.id),
        action="CANCEL",
        change_data={"from_status": previous_status, "to_status": order.status},
        ip_address=request.META.get("REMOTE_ADDR"),
        user_agent=request.META.get("HTTP_USER_AGENT", ""),
    )

    # Trigger customer notification (email/SMS) via notification service (placeholder implementation).
    send_order_cancelled_notification(order)

    messages.success(request, "Order cancelled successfully.")
    return redirect("admin_orders_list")


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminOrderCreateView(View):
    """
    Basic Create Order screen for D2C LPG.
    Uses shared create_order service; later we will plug in pricing and Zoho sync.
    """

    template_name = "adminportal/order_create.html"

    def get(self, request):
        form = OrderCreateForm()
        return render(
            request,
            self.template_name,
            {"form": form, "active_nav": "orders", "topbar_title": "Create D2C LPG Order"},
        )

    def post(self, request):
        form = OrderCreateForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {"form": form, "active_nav": "orders", "topbar_title": "Create D2C LPG Order"},
            )

        account = form.cleaned_data["account"]
        if account.is_on_hold or not account.is_active:
            form.add_error(
                "account",
                "This customer account is on hold or inactive; new orders are not allowed.",
            )
            return render(request, self.template_name, {"form": form})

        delivery_address = form.cleaned_data["delivery_address"]
        delivery_site = form.cleaned_data.get("delivery_site")
        required_delivery_date = form.cleaned_data["required_delivery_date"]

        product = form.cleaned_data["product"]
        quantity = float(form.cleaned_data["quantity"])
        unit_price_value = form.cleaned_data.get("unit_price")

        if unit_price_value in (None, ""):
            # Auto pricing from customer/global price lists
            unit_price = float(
                get_effective_unit_price(
                    account=account, product=product, quantity=quantity
                )
            )
        else:
            unit_price = float(unit_price_value)
        special_instructions = form.cleaned_data.get("special_instructions") or ""

        # For now, take snapshots from account; later can be extended with per-contact data.
        customer_name = account.customer_name
        company_name = account.company_name or account.display_name

        order = create_order(
            account=account,
            created_by=request.user,
            customer_name=customer_name,
            company_name=company_name,
            order_date=required_delivery_date,  # or timezone.now().date()
            required_delivery_date=required_delivery_date,
            delivery_site=delivery_site,
            delivery_address=delivery_address,
            special_instructions=special_instructions,
            items=[
                OrderItemInput(
                    product_id=product.id,
                    sku=product.sku,
                    description=product.name,
                    quantity=quantity,
                    unit_price=unit_price,
                )
            ],
        )

        AuditLog.objects.create(
            user=request.user,
            account=order.account,
            entity_type="ORDER",
            entity_id=str(order.id),
            action="CREATE",
            change_data={"created_via": "ADMIN_PORTAL"},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

        # Trigger customer notification (placeholder).
        send_order_created_notification(order)

        messages.success(request, "Order created successfully.")
        return redirect("admin_order_detail", pk=order.pk)


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminUserListView(View):
    """
    List of internal portal users (admins + others), with filters.
    """

    template_name = "adminportal/users_list.html"

    def get(self, request):
        qs = PortalUser.objects.all().order_by("email")

        search = request.GET.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(email__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )

        is_admin_filter = request.GET.get("is_admin", "")
        if is_admin_filter == "1":
            qs = qs.filter(is_admin=True)
        elif is_admin_filter == "0":
            qs = qs.filter(is_admin=False)

        return render(
            request,
            self.template_name,
            {
                "rows": qs,
                "search": search,
                "is_admin_filter": is_admin_filter,
                "active_nav": "users_roles",
                "topbar_title": "Users & Roles",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminUserDetailView(View):
    """
    Detail view for a portal user.
    """

    template_name = "adminportal/user_detail.html"

    def get(self, request, pk: int):
        user = get_object_or_404(PortalUser, pk=pk)
        return render(
            request,
            self.template_name,
            {
                "user_obj": user,
                "active_nav": "users_roles",
                "topbar_title": f"User — {user.email}",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminUserCreateView(View):
    """
    Create a new internal admin/staff user.
    """

    template_name = "adminportal/user_form.html"

    def get(self, request):
        form = AdminUserCreateForm()
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "active_nav": "users_roles",
                "topbar_title": "Create User",
            },
        )

    def post(self, request):
        form = AdminUserCreateForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "form": form,
                    "active_nav": "users_roles",
                    "topbar_title": "Create User",
                },
            )

        user: PortalUser = form.save()

        AuditLog.objects.create(
            user=request.user,
            account=None,
            entity_type="USER",
            entity_id=str(user.id),
            action="CREATE_ADMIN",
            change_data={
                "email": user.email,
                "admin_role": user.admin_role,
                "admin_brand_scope": user.admin_brand_scope,
            },
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

        send_admin_user_created_notification(user)

        messages.success(request, "User created successfully.")
        return redirect("admin_users_list")


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminUserEditView(View):
    """
    Edit admin flags/roles for an internal user.
    """

    template_name = "adminportal/user_form.html"

    def get(self, request, pk: int):
        user = get_object_or_404(PortalUser, pk=pk)
        form = AdminUserEditForm(instance=user)
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "user_obj": user,
                "active_nav": "users_roles",
                "topbar_title": "Edit User",
            },
        )

    def post(self, request, pk: int):
        user = get_object_or_404(PortalUser, pk=pk)
        before = {
            "is_admin": user.is_admin,
            "admin_brand_scope": user.admin_brand_scope,
            "admin_role": user.admin_role,
            "is_active": user.is_active,
        }
        form = AdminUserEditForm(request.POST, instance=user)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "form": form,
                    "user_obj": user,
                    "active_nav": "users_roles",
                    "topbar_title": "Edit User",
                },
            )

        user = form.save()

        AuditLog.objects.create(
            user=request.user,
            account=None,
            entity_type="USER",
            entity_id=str(user.id),
            action="UPDATE_ADMIN",
            change_data={"before": before, "after": {
                "is_admin": user.is_admin,
                "admin_brand_scope": user.admin_brand_scope,
                "admin_role": user.admin_role,
                "is_active": user.is_active,
            }},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

        if before["admin_role"] != user.admin_role or before["admin_brand_scope"] != user.admin_brand_scope:
            send_admin_user_role_changed_notification(
                user, before.get("admin_role"), user.admin_role
            )

        messages.success(request, "User updated successfully.")
        return redirect("admin_user_detail", pk=user.pk)


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminIntegrationConfigListView(View):
    """
    Manage IntegrationConfig entries.
    """

    template_name = "adminportal/integrations_list.html"

    def get(self, request):
        qs = IntegrationConfig.objects.all().order_by("system_type", "environment", "name")
        return render(
            request,
            self.template_name,
            {
                "rows": qs,
                "active_nav": "integrations",
                "topbar_title": "Integrations",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminIntegrationConfigCreateView(View):
    template_name = "adminportal/integration_form.html"

    def get(self, request):
        form = IntegrationConfigForm()
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "active_nav": "integrations",
                "topbar_title": "Create Integration Config",
            },
        )

    def post(self, request):
        form = IntegrationConfigForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "form": form,
                    "active_nav": "integrations",
                    "topbar_title": "Create Integration Config",
                },
            )
        cfg = form.save()
        AuditLog.objects.create(
            user=request.user,
            account=None,
            entity_type="INTEGRATION_CONFIG",
            entity_id=str(cfg.id),
            action="CREATE",
            change_data={"name": cfg.name, "system_type": cfg.system_type},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )
        messages.success(request, "Integration configuration created.")
        return redirect("admin_integrations_list")


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminIntegrationConfigEditView(View):
    template_name = "adminportal/integration_form.html"

    def get(self, request, pk: int):
        cfg = get_object_or_404(IntegrationConfig, pk=pk)
        form = IntegrationConfigForm(instance=cfg)
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "config": cfg,
                "active_nav": "integrations",
                "topbar_title": "Edit Integration Config",
            },
        )

    def post(self, request, pk: int):
        cfg = get_object_or_404(IntegrationConfig, pk=pk)
        form = IntegrationConfigForm(request.POST, instance=cfg)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "form": form,
                    "config": cfg,
                    "active_nav": "integrations",
                    "topbar_title": "Edit Integration Config",
                },
            )
        form.save()
        AuditLog.objects.create(
            user=request.user,
            account=None,
            entity_type="INTEGRATION_CONFIG",
            entity_id=str(cfg.id),
            action="UPDATE",
            change_data={},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )
        messages.success(request, "Integration configuration updated.")
        return redirect("admin_integrations_list")


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminReportsDashboardView(View):
    """
    Simple reports dashboard (orders, revenue, customers, outstanding).
    """

    template_name = "adminportal/reports_dashboard.html"

    def get(self, request):
        date_from = request.GET.get("date_from") or None
        date_to = request.GET.get("date_to") or None

        orders_qs = Order.objects.all()
        invoices_qs = Invoice.objects.all()

        if date_from:
            orders_qs = orders_qs.filter(order_date__gte=date_from)
            invoices_qs = invoices_qs.filter(invoice_date__gte=date_from)
        if date_to:
            orders_qs = orders_qs.filter(order_date__lte=date_to)
            invoices_qs = invoices_qs.filter(invoice_date__lte=date_to)

        from django.db.models import Sum

        orders_count = orders_qs.count()
        customers_count = PortalAccount.objects.count()
        revenue_summary = invoices_qs.aggregate(total_revenue=Sum("total_amount"))
        outstanding_summary = invoices_qs.aggregate(outstanding=Sum("balance_due"))

        return render(
            request,
            self.template_name,
            {
                "date_from": date_from or "",
                "date_to": date_to or "",
                "orders_count": orders_count,
                "customers_count": customers_count,
                "revenue_summary": revenue_summary,
                "outstanding_summary": outstanding_summary,
                "active_nav": "reports",
                "topbar_title": "Reports",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminAuditLogListView(View):
    """
    Audit log viewer with basic filters and pagination.
    """

    template_name = "adminportal/audit_logs_list.html"

    def get(self, request):
        qs = AuditLog.objects.select_related("user", "account").all().order_by(
            "-created_at"
        )

        entity_type = request.GET.get("entity_type", "").strip()
        if entity_type:
            qs = qs.filter(entity_type__iexact=entity_type)

        user_email = request.GET.get("user_email", "").strip()
        if user_email:
            qs = qs.filter(user__email__icontains=user_email)

        date_from = request.GET.get("date_from") or None
        date_to = request.GET.get("date_to") or None
        if date_from:
            qs = qs.filter(created_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(created_at__date__lte=date_to)

        return render(
            request,
            self.template_name,
            {
                "rows": qs,
                "entity_type": entity_type,
                "user_email": user_email,
                "date_from": date_from or "",
                "date_to": date_to or "",
                "active_nav": "audit_logs",
                "topbar_title": "Audit Logs",
            },
        )


@method_decorator(login_required(login_url="admin_login"), name="dispatch")
class AdminPortalSettingsView(View):
    """
    Simple global settings form for portal (branding, timezone, language, email/SMS).
    """

    template_name = "adminportal/settings_form.html"

    def get_settings_instance(self) -> PortalSettings:
        obj, _ = PortalSettings.objects.get_or_create(
            id=1,
            defaults={
                "branding_name": "Puregas / Macedon Portal",
                "default_timezone": "Australia/Melbourne",
                "default_language": "en",
            },
        )
        return obj

    def get(self, request):
        settings_obj = self.get_settings_instance()
        form = PortalSettingsForm(instance=settings_obj)
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "active_nav": "settings",
                "topbar_title": "Portal Settings",
            },
        )

    def post(self, request):
        settings_obj = self.get_settings_instance()
        form = PortalSettingsForm(request.POST, instance=settings_obj)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    "form": form,
                    "active_nav": "settings",
                    "topbar_title": "Portal Settings",
                },
            )
        form.save()
        AuditLog.objects.create(
            user=request.user,
            account=None,
            entity_type="SETTINGS",
            entity_id=str(settings_obj.id),
            action="UPDATE",
            change_data={},
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )
        messages.success(request, "Portal settings updated.")
        return redirect("admin_settings")


def admin_logout_view(request):
    logout(request)
    return redirect("admin_login")

