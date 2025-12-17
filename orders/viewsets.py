from rest_framework import permissions, viewsets

from .models import Order
from .serializers import OrderSerializer


class OrderViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Reusable API for listing and retrieving orders.
    We start read-only; create/update will be added once the Admin create/edit flow is finalised.
    """

    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = (
            Order.objects.select_related("account", "delivery_address", "delivery_site")
            .prefetch_related("items")
            .order_by("-created_at")
        )
        # Later we can filter by account/role from request.user here.
        return qs


