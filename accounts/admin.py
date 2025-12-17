from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import PortalUser, PortalAccount, PortalUserAccountLink


@admin.register(PortalUser)
class PortalUserAdmin(BaseUserAdmin):
    model = PortalUser
    list_display = ("email", "first_name", "last_name", "is_admin", "is_active")
    list_filter = ("is_admin", "is_active", "admin_brand_scope")
    search_fields = ("email", "first_name", "last_name")
    ordering = ("email",)

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name")}),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_admin",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("Admin Meta", {"fields": ("admin_brand_scope", "admin_role")}),
        ("Important dates", {"fields": ("last_login", "created_at")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "password1",
                    "password2",
                    "is_admin",
                    "is_staff",
                    "is_superuser",
                ),
            },
        ),
    )

    filter_horizontal = ("groups", "user_permissions")


@admin.register(PortalAccount)
class PortalAccountAdmin(admin.ModelAdmin):
    list_display = (
        "display_name",
        "account_type",
        "brand_theme",
        "customer_name",
        "mobile",
        "email",
        "is_active",
        "is_on_hold",
    )
    list_filter = ("account_type", "brand_theme", "is_active", "is_on_hold")
    search_fields = ("display_name", "customer_name", "company_name", "mobile", "email")


@admin.register(PortalUserAccountLink)
class PortalUserAccountLinkAdmin(admin.ModelAdmin):
    list_display = ("user", "account", "role", "is_primary", "created_at")
    list_filter = ("role", "is_primary")
    search_fields = ("user__email", "account__display_name")

