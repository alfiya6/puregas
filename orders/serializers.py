from rest_framework import serializers

from .models import Order, OrderItem


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product",
            "sku",
            "description",
            "quantity",
            "unit_price",
            "line_total",
            "full_qty",
            "empty_qty",
            "extra_data",
        ]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "portal_order_number",
            "account",
            "created_by_user",
            "customer_name_snapshot",
            "company_name_snapshot",
            "order_date",
            "required_delivery_date",
            "delivery_site",
            "delivery_address",
            "special_instructions",
            "status",
            "payment_status",
            "internal_notes",
            "approval_details",
            "assigned_staff",
            "dispatch_notes",
            "external_system",
            "external_order_id",
            "cost_total",
            "margin_total",
            "total_amount",
            "delivered_at",
            "sync_status",
            "last_synced_at",
            "payment_method",
            "created_at",
            "updated_at",
            "items",
        ]


