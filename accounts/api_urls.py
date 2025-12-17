from rest_framework.routers import DefaultRouter

from .viewsets import PortalAccountViewSet

router = DefaultRouter()
router.register(r"accounts", PortalAccountViewSet, basename="portalaccount")

urlpatterns = router.urls


