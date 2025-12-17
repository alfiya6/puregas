from typing import Optional

from accounts.models import PortalUser
from orders.models import Order
from customers.models import CustomerAddress


def send_order_cancelled_notification(order: Order, recipient: Optional[PortalUser] = None) -> None:
    """
    Placeholder for sending order-cancelled notification (email/SMS).

    In future we will:
    - Render email/SMS templates
    - Call email/SMS providers
    - Log to notifications table if needed
    """
    # TODO: implement real email/SMS sending
    return None


def send_order_created_notification(order: Order, recipient: Optional[PortalUser] = None) -> None:
    """
    Placeholder for sending order-created notification to customer.
    """
    # TODO: implement real email/SMS sending
    return None


def send_address_rejected_notification(
    address: CustomerAddress,
    remarks: str,
    recipient: Optional[PortalUser] = None,
) -> None:
    """
    Placeholder for notifying customer/admin when an address is rejected.
    """
    # TODO: implement real email/SMS sending
    return None


def send_admin_user_created_notification(user: PortalUser) -> None:
    """
    Placeholder notification when a new admin user is created.
    """
    # TODO: implement real email/SMS sending
    return None


def send_admin_user_role_changed_notification(
    user: PortalUser, before_role: str | None, after_role: str | None
) -> None:
    """
    Placeholder notification when an admin user's role/brand scope changes.
    """
    # TODO: implement real email/SMS sending
    return None


