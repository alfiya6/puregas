from rest_framework import permissions, viewsets

from .models import PortalAccount
from .serializers import PortalAccountSerializer


class PortalAccountViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only API for portal accounts, for reuse by admin and customer UIs.
    """

    serializer_class = PortalAccountSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = PortalAccount.objects.all().order_by("display_name")

        account_type = self.request.query_params.get("account_type")
        if account_type:
            qs = qs.filter(account_type=account_type)

        status = self.request.query_params.get("status")
        if status == "active":
            qs = qs.filter(is_active=True, is_on_hold=False)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        elif status == "hold":
            qs = qs.filter(is_on_hold=True)

        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(
                models.Q(display_name__icontains=search)
                | models.Q(customer_name__icontains=search)
                | models.Q(company_name__icontains=search)
                | models.Q(email__icontains=search)
                | models.Q(mobile__icontains=search)
            )

        return qs


