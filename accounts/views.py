# from django.shortcuts import render

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from core.api import IsAdminRole, errors
from core.exceptions import InvalidInput

from . import services
from .models import User, UserStatus
from .serializers import (
    ChangePasswordSerializer, CustomerListSerializer, CustomerStatusSerializer, LoginResponseSerializer,
    LoginSerializer, LogoutSerializer, ProfileUpdateSerializer, RegisterSerializer, UserSerializer,
)


class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Auth"], summary="Register a new customer",
        description="Creates the customer account and their wallet in one step.",
        request=RegisterSerializer,
        responses={201: UserSerializer, **errors(400, 409)},
    )
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.register_customer(**serializer.validated_data)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        tags=["Auth"], summary="Log in with email or phone",
        description="Returns a short-lived access token and a refresh token. Limited to 10 attempts per minute.",
        request=LoginSerializer,
        responses={200: LoginResponseSerializer, **errors(400, 401, 403, 429)},
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.authenticate(**serializer.validated_data)
        refresh = RefreshToken.for_user(user)
        return Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "user": UserSerializer(user).data,
        })


@extend_schema(tags=["Auth"], summary="Get a new access token",
               description="Send the refresh token. A NEW refresh token is returned and the old one stops working.")
class RefreshView(TokenRefreshView):
    pass


class LogoutView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Auth"], summary="Log out",
        description="Invalidates the refresh token. (The access token simply expires within minutes.)",
        request=LogoutSerializer, responses={204: None, **errors(400)},
    )
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            RefreshToken(serializer.validated_data["refresh"]).blacklist()
        except TokenError:
            raise InvalidInput(
                "The refresh token is invalid or expired.", code="INVALID_TOKEN")
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Profile"], summary="Get my profile",
                   responses={200: UserSerializer, **errors(401)})
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    @extend_schema(
        tags=["Profile"], summary="Update my profile (customers)",
        description="Requires the current password.",
        request=ProfileUpdateSerializer, responses={
            200: UserSerializer, **errors(400, 401, 403, 409)},
    )
    def put(self, request):
        serializer = ProfileUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.update_profile(
            user=request.user, **serializer.validated_data)
        return Response(UserSerializer(user).data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Profile"], summary="Change my password",
        description="All existing tokens stop working; log in again afterwards.",
        request=ChangePasswordSerializer, responses={
            204: None, **errors(400, 401)},
    )
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.change_password(user=request.user, **
                                 serializer.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomerListView(ListAPIView):
    """Admin: list or search customers."""
    permission_classes = [IsAuthenticated, IsAdminRole]
    serializer_class = CustomerListSerializer

    @extend_schema(
        tags=["Admin - Customers"], summary="List or search customers",
        parameters=[OpenApiParameter(
            "search", str, description="Matches name, email or phone")],
        responses={200: CustomerListSerializer(many=True), **errors(401, 403)},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return User.objects.none()
        term = self.request.query_params.get("search")
        if term:
            return services.search_customers(actor=self.request.user, term=term)
        return services.list_customers(actor=self.request.user)


class CustomerStatusView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    @extend_schema(
        tags=["Admin - Customers"], summary="Activate or deactivate a customer",
        description="Inactive customers cannot log in or move money. The customer is notified and the change is audited.",
        request=CustomerStatusSerializer, responses={
            200: UserSerializer, **errors(400, 401, 403, 404)},
    )
    def patch(self, request, user_id):
        serializer = CustomerStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        customer = services.set_customer_status(
            actor=request.user, user_id=user_id, active=data["status"] == UserStatus.ACTIVE,
            reason=data.get("reason") or "Administrative status change",
        )
        return Response(UserSerializer(customer).data)
