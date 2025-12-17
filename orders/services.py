from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from django.db import transaction
from django.utils import timezone

from decimal import Decimal

from accounts.models import PortalAccount, PortalUser
from customers.models import CustomerAddress, CustomerSite
from .models import Order, OrderItem, Product, AccountPriceOverride, PriceListItem


@dataclass
class OrderItemInput:
    product_id: int | None
    sku: str | None
    description: str
    quantity: float
    unit_price: float
    full_qty: float | None = None
    empty_qty: float | None = None


@transaction.atomic
def create_order(
    *,
    account: PortalAccount,
    created_by: PortalUser | None,
    customer_name: str,
    company_name: str | None,
    order_date,
    required_delivery_date=None,
    delivery_site: CustomerSite | None = None,
    delivery_address: CustomerAddress | None = None,
    special_instructions: str | None = None,
    items: Iterable[OrderItemInput] = (),
) -> Order:
    """
    Basic reusable create order function.
    Pricing/tax/Zoho/SAP calls will be added here later so all flows share them.
    """
    # Generate a simple portal_order_number for now; later we can use a more
    # advanced sequence or per-brand format.
    ts = timezone.now().strftime("%Y%m%d%H%M%S")
    portal_order_number = f"PO-{account.id}-{ts}"

    order = Order.objects.create(
        portal_order_number=portal_order_number,
        account=account,
        created_by_user=created_by,
        customer_name_snapshot=customer_name,
        company_name_snapshot=company_name or "",
        order_date=order_date,
        required_delivery_date=required_delivery_date,
        delivery_site=delivery_site,
        delivery_address=delivery_address,
        special_instructions=special_instructions or "",
    )

    total = 0
    for item_in in items:
        product = (
            Product.objects.get(pk=item_in.product_id)
            if item_in.product_id is not None
            else None
        )
        line_total = float(item_in.quantity) * float(item_in.unit_price)
        total += line_total

        OrderItem.objects.create(
            order=order,
            product=product,
            sku=item_in.sku or (product.sku if product else ""),
            description=item_in.description,
            quantity=item_in.quantity,
            unit_price=item_in.unit_price,
            line_total=line_total,
            full_qty=item_in.full_qty,
            empty_qty=item_in.empty_qty,
        )

    order.total_amount = total
    order.save(update_fields=["total_amount"])
    return order


def get_effective_unit_price(
    *, account: PortalAccount, product: Product, quantity: Decimal | float
) -> Decimal:
    """
    Determine the unit price for a given account + product + quantity using:
    1. AccountPriceOverride
    2. Global price list items with optional quantity tiers
    """
    # 1. Account-specific override
    override = AccountPriceOverride.objects.filter(
        account=account, product=product
    ).first()
    if override:
        return override.unit_price

    # 2. Global price lists (simple tiering based on min/max qty)
    qty = Decimal(str(quantity))
    pli_qs = PriceListItem.objects.filter(product=product)
    candidate = (
        pli_qs.filter(
            models.Q(min_qty__isnull=True) | models.Q(min_qty__lte=qty),
            models.Q(max_qty__isnull=True) | models.Q(max_qty__gte=qty),
        )
        .order_by("-min_qty")
        .first()
    )
    if candidate:
        return candidate.unit_price

    # Fallback if nothing configured
    return Decimal("0")


