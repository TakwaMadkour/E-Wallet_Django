# from django.shortcuts import render

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from core.api import IsAdminRole, IsCustomerRole, errors
from transactions.models import LedgerEntry
from transactions.serializers import LedgerEntrySerializer

from . import services
from .serializers import (
    HistoryQuerySerializer, RecipientLookupQuerySerializer, RecipientSerializer, WalletCreateSerializer, WalletSerializer,
)


class MyWalletView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Wallets"], summary="My wallet and balance",
                   responses={200: WalletSerializer, **errors(401, 404)})
    def get(self, request):
        return Response(WalletSerializer(services.get_wallet_for_user(user=request.user)).data)


class WalletCreateView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    @extend_schema(tags=["Admin - Customers"], summary="Create a wallet for a customer that has none",
                   request=WalletCreateSerializer,
                   responses={201: WalletSerializer, **errors(400, 401, 403, 404, 409)})
    def post(self, request):
        serializer = WalletCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        wallet = services.create_wallet(
            actor=request.user, user_id=serializer.validated_data["user_id"])
        wallet = services.get_wallet(
            wallet_id=wallet.pk, actor=request.user)  # adds the balance
        return Response(WalletSerializer(wallet).data, status=status.HTTP_201_CREATED)


class WalletDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Wallets"], summary="Get a wallet and its balance (owner or admin)",
                   responses={200: WalletSerializer, **errors(401, 403, 404)})
    def get(self, request, wallet_id):
        return Response(WalletSerializer(services.get_wallet(wallet_id=wallet_id, actor=request.user)).data)


class WalletHistoryView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LedgerEntrySerializer

    @extend_schema(tags=["Wallets"], summary="Wallet transaction history, newest first (owner or admin)",
                   parameters=[HistoryQuerySerializer],
                   responses={200: LedgerEntrySerializer(many=True), **errors(400, 401, 403, 404)})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return LedgerEntry.objects.none()
        query = HistoryQuerySerializer(data=self.request.query_params.dict())
        query.is_valid(raise_exception=True)
        return services.history(wallet_id=self.kwargs["wallet_id"], actor=self.request.user,
                                filters=query.validated_data)


class RecipientLookupView(APIView):
    permission_classes = [IsAuthenticated, IsCustomerRole]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "lookup"

    @extend_schema(
        tags=["Wallets"], summary="Find the receiver of a transfer by phone number",
        description=("For the transfer screen. Returns the wallet id and a MASKED name (for example 'Sara S.') "
                     "so the sender can check who they are paying. Unknown, inactive and admin numbers all "
                     "return the same 404. Limited to 20 lookups per minute."),
        parameters=[RecipientLookupQuerySerializer],
        responses={200: RecipientSerializer, **
                   errors(400, 401, 403, 404, 429)},
    )
    def get(self, request):
        query = RecipientLookupQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        recipient = services.lookup_recipient(
            actor=request.user, phone=query.validated_data["phone"])
        return Response(RecipientSerializer(recipient).data)
