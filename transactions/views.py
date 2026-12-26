# from django.shortcuts import render

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import (
    IDEMPOTENCY_KEY_PARAM, IsAdminRole, IsCustomerRole, errors, get_idempotency_key,
)

from . import intents, services, statements
from .models import LedgerEntry, Transaction, TransactionIntent
from .serializers import (
    AdminTransactionSerializer, AmountSerializer, IntentCreateSerializer, IntentSerializer, IntentTransitionSerializer,
    LedgerEntrySerializer, PostingResultSerializer, ReversalSerializer, StatementQuerySerializer,
    StatementSerializer, TransactionSerializer, TransferQuoteSerializer, TransferSerializer,
)

POSTING_RESPONSES = {
    201: OpenApiResponse(PostingResultSerializer, description="Posted"),
    200: OpenApiResponse(PostingResultSerializer,
                         description="Retry of an earlier request: the original result, nothing new posted"),
}


def _posting_response(result):
    return Response(PostingResultSerializer(result).data,
                    status=status.HTTP_200_OK if result.replayed else status.HTTP_201_CREATED)


def _csv_response(text, filename):
    response = HttpResponse(text, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


# customer money operations
class DepositView(APIView):
    permission_classes = [IsAuthenticated, IsCustomerRole]

    @extend_schema(
        tags=["Money"], summary="Deposit into my wallet", parameters=[IDEMPOTENCY_KEY_PARAM],
        request=AmountSerializer, responses={
            **POSTING_RESPONSES, **errors(400, 401, 403, 404, 409, 422)},
    )
    def post(self, request, wallet_id):
        serializer = AmountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.deposit(
            actor=request.user, wallet_id=wallet_id, amount=str(
                serializer.validated_data["amount"]),
            idempotency_key=get_idempotency_key(request))
        return _posting_response(result)


class WithdrawView(APIView):
    permission_classes = [IsAuthenticated, IsCustomerRole]

    @extend_schema(
        tags=["Money"], summary="Withdraw from my wallet", parameters=[IDEMPOTENCY_KEY_PARAM],
        request=AmountSerializer, responses={
            **POSTING_RESPONSES, **errors(400, 401, 403, 404, 409, 422)},
    )
    def post(self, request, wallet_id):
        serializer = AmountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.withdraw(
            actor=request.user, wallet_id=wallet_id, amount=str(
                serializer.validated_data["amount"]),
            idempotency_key=get_idempotency_key(request))
        return _posting_response(result)


class TransferView(APIView):
    permission_classes = [IsAuthenticated, IsCustomerRole]

    @extend_schema(
        tags=["Money"], summary="Transfer from my wallet to another wallet",
        description="The sender pays the amount plus the configured fee. The receiver's balance is never shown.",
        parameters=[IDEMPOTENCY_KEY_PARAM],
        request=TransferSerializer, responses={
            **POSTING_RESPONSES, **errors(400, 401, 403, 404, 409, 422)},
    )
    def post(self, request, wallet_id):
        serializer = TransferSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = services.transfer(
            actor=request.user, sender_wallet_id=wallet_id, receiver_wallet_id=data[
                "to_wallet_id"],
            amount=str(data["amount"]), idempotency_key=get_idempotency_key(request))
        return _posting_response(result)


# statements
class StatementView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Statements"], summary="Wallet statement (JSON)",
        description="Opening/closing balance, a running balance per line, and totals. Owner or admin.",
        parameters=[StatementQuerySerializer],
        responses={200: StatementSerializer, **errors(400, 401, 403, 404)},
    )
    def get(self, request, wallet_id):
        query = StatementQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        statement = statements.build_statement(
            actor=request.user, wallet_id=wallet_id,
            start_date=query.validated_data.get("start_date"),
            end_date=query.validated_data.get("end_date"))
        return Response(StatementSerializer(statement).data)


class StatementCsvView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Statements"], summary="Wallet statement (CSV download)",
        parameters=[StatementQuerySerializer],
        responses={(200, "text/csv"): OpenApiTypes.STR,
                   **errors(400, 401, 403, 404)},
    )
    def get(self, request, wallet_id):
        query = StatementQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        statement = statements.build_statement(
            actor=request.user, wallet_id=wallet_id,
            start_date=query.validated_data.get("start_date"),
            end_date=query.validated_data.get("end_date"))
        return _csv_response(statements.statement_to_csv(statement), f"statement_wallet_{wallet_id}.csv")


# admin: transactions
class TransactionListView(ListAPIView):
    permission_classes = [IsAuthenticated, IsAdminRole]
    serializer_class = AdminTransactionSerializer

    @extend_schema(tags=["Admin - Transactions"], summary="List all transactions",
                   responses={200: AdminTransactionSerializer(many=True), **errors(401, 403)})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Transaction.objects.none()
        return services.list_transactions(
            actor=self.request.user).prefetch_related("ledger_entries")


class LedgerEntryListView(ListAPIView):
    permission_classes = [IsAuthenticated, IsAdminRole]
    serializer_class = LedgerEntrySerializer

    @extend_schema(tags=["Admin - Transactions"], summary="List all wallet ledger entries",
                   responses={200: LedgerEntrySerializer(many=True), **errors(401, 403)})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return LedgerEntry.objects.none()
        return services.list_ledger_entries(actor=self.request.user)


class ReverseTransactionView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    @extend_schema(
        tags=["Admin - Transactions"], summary="Reverse a transaction",
        description=("Posts an offsetting transaction; the original is never edited. Allowed once per "
                     "transaction, and only if whoever received the money still has it."),
        parameters=[IDEMPOTENCY_KEY_PARAM],
        request=ReversalSerializer, responses={
            **POSTING_RESPONSES, **errors(400, 401, 403, 404, 409, 422)},
    )
    def post(self, request, transaction_id):
        serializer = ReversalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.reverse(
            actor=request.user, transaction_id=transaction_id,
            idempotency_key=get_idempotency_key(request),
            reason=serializer.validated_data.get("reason") or "Administrative reversal")
        return _posting_response(result)


class TransactionReportView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    @extend_schema(tags=["Admin - Transactions"], summary="Export all transactions (CSV download)",
                   responses={(200, "text/csv"): OpenApiTypes.STR, **errors(401, 403)})
    def get(self, request):
        return _csv_response(statements.admin_report_to_csv(actor=request.user), "transactions_report.csv")


# intents
@extend_schema_view(
    get=extend_schema(tags=["Intents"], summary="List all intents (admin)",
                      responses={200: IntentSerializer(many=True), **errors(401, 403)}),
    post=extend_schema(
        tags=["Intents"], summary="Create an intent (customer)",
        description=("A request to be processed later. It never moves money or changes a balance. "
                     "Send the same Idempotency-Key to retry safely."),
        parameters=[IDEMPOTENCY_KEY_PARAM], request=IntentCreateSerializer,
        responses={201: OpenApiResponse(IntentSerializer, description="Created"),
                   200: OpenApiResponse(IntentSerializer, description="Retry: the existing intent"),
                   **errors(400, 401, 403, 404, 409)}),
)
class IntentListCreateView(ListAPIView):
    serializer_class = IntentSerializer

    def get_permissions(self):
        role = IsCustomerRole if self.request.method == "POST" else IsAdminRole
        return [IsAuthenticated(), role()]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TransactionIntent.objects.none()
        return intents.list_intents(actor=self.request.user)

    def post(self, request):
        serializer = IntentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        intent, created = intents.create_intent(
            actor=request.user, wallet_id=data["wallet_id"], operation=data["operation"],
            amount=str(data["amount"]), idempotency_key=get_idempotency_key(request),
            counterparty_wallet_id=data.get("counterparty_wallet_id"))
        return Response(IntentSerializer(intent).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class IntentTransitionView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    @extend_schema(
        tags=["Intents"], summary="Move an intent to a new state (admin)",
        description=("pending -> processing/failed/cancelled; processing -> completed/failed. "
                     "completed, failed and cancelled are final. The customer is notified."),
        request=IntentTransitionSerializer, responses={
            200: IntentSerializer, **errors(400, 401, 403, 404, 422)},
    )
    def post(self, request, intent_id):
        serializer = IntentTransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        intent = intents.transition_intent(
            actor=request.user, intent_id=intent_id, new_state=serializer.validated_data[
                "state"],
            reason=serializer.validated_data.get("reason"))
        return Response(IntentSerializer(intent).data)


class IntentExecuteView(APIView):
    permission_classes = [IsAuthenticated, IsCustomerRole]

    @extend_schema(tags=["Intents"], summary="Turn my pending request into a real transaction",
                   request=None,
                   responses={200: IntentSerializer, **errors(401, 403, 404, 422)})
    def post(self, request, intent_id):
        intent, _ = intents.execute_intent(
            actor=request.user, intent_id=intent_id)
        return Response(IntentSerializer(intent).data)


class IntentCancelView(APIView):
    permission_classes = [IsAuthenticated, IsCustomerRole]

    @extend_schema(tags=["Intents"], summary="Cancel my pending request", request=None,
                   responses={200: IntentSerializer, **errors(401, 403, 404, 422)})
    def post(self, request, intent_id):
        intent = intents.cancel_intent(actor=request.user, intent_id=intent_id)
        return Response(IntentSerializer(intent).data)


class TransferQuoteView(APIView):
    permission_classes = [IsAuthenticated, IsCustomerRole]

    @extend_schema(
        tags=["Money"], summary="Preview a transfer: fee, total and balance afterwards",
        description=("For the confirmation screen. Nothing is saved and no Idempotency-Key is needed. "
                     "If a limit or the balance would stop the transfer, the answer is still 200 with "
                     "can_transfer = false and the reason in `problem`."),
        request=TransferSerializer, responses={
            200: TransferQuoteSerializer, **errors(400, 401, 403, 404)},
    )
    def post(self, request, wallet_id):
        serializer = TransferSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        quote = services.quote_transfer(
            actor=request.user, sender_wallet_id=wallet_id, receiver_wallet_id=data[
                "to_wallet_id"],
            amount=str(data["amount"]))
        return Response(TransferQuoteSerializer(quote).data)


class MyIntentListView(ListAPIView):
    permission_classes = [IsAuthenticated, IsCustomerRole]
    serializer_class = IntentSerializer

    @extend_schema(tags=["Intents"], summary="My intents, newest first (customer)",
                   responses={200: IntentSerializer(many=True), **errors(401, 403)})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TransactionIntent.objects.none()
        return intents.list_my_intents(actor=self.request.user)
