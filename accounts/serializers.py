from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import PortalUser, PortalAccount


class PortalUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = PortalUser
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "is_admin",
            "admin_brand_scope",
            "admin_role",
            "is_active",
        ]


class EmailTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Custom JWT serializer that uses email as the identifier.
    """

    username_field = PortalUser.USERNAME_FIELD


class PortalAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = PortalAccount
        fields = [
            "id",
            "account_type",
            "brand_theme",
            "customer_name",
            "company_name",
            "mobile",
            "email",
            "display_name",
            "is_active",
            "is_on_hold",
            "on_hold_reason",
            "annual_charges_enabled",
            "annual_charge_amount",
            "created_at",
        ]




