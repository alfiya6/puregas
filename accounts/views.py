from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .serializers import PortalUserSerializer, EmailTokenObtainPairSerializer


class EmailTokenObtainPairView(TokenObtainPairView):
    """
    JWT login view that authenticates using email and password.
    """

    serializer_class = EmailTokenObtainPairSerializer


class MeView(APIView):
    """
    Returns the currently authenticated user's basic profile.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = PortalUserSerializer(request.user)
        return Response(serializer.data)

