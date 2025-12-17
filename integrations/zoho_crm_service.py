from django.utils import timezone

from orders.models import Order
from customers.models import CustomerAddress


def create_d2c_sales_order_in_zoho(order: Order) -> str:
    """
    Placeholder for Zoho CRM Sales Order integration.

    Real implementation will:
    - Build Zoho payload from order + order items
    - Use IntegrationConfig to get base_url and credentials
    - Call Zoho's Sales Order API
    - Return Zoho SalesOrder ID
    """
    # For now we simulate an external id so the portal flow is complete.
    return f"ZOHO-{order.id}-{int(timezone.now().timestamp())}"


def upsert_address_in_zoho(address: CustomerAddress) -> str:
    """
    Placeholder for creating/updating an address in Zoho CRM.

    Real implementation will:
    - Build payload from address + account
    - Call Zoho CRM API
    - Return Zoho address/subform ID
    """
    return f"ZOHOADDR-{address.id}-{int(timezone.now().timestamp())}"


