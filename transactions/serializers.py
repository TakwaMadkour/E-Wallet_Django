from wallets.services import mask_name
from decimal import Decimal

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from core.api import MoneyField

from .models import IntentOperation, IntentState, LedgerEntry, Transaction, TransactionIntent


class AmountSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=16, decimal_places=2, min_value=Decimal("0.01"),
        help_text="Amount in EGP with at most 2 decimals, e.g. 150.50")


class TransferSerializer(AmountSerializer):
    to_wallet_id = serializers.IntegerField(
        min_value=1, help_text="Wallet ID of the receiver")


class ReversalSerializer(serializers.Serializer):
    reason = serializers.CharField(
        required=False, allow_blank=True, max_length=500)


class TransactionSerializer(serializers.ModelSerializer):
    amount = MoneyField(source="amount_minor", help_text="Amount in EGP")
    workflow_state = serializers.SerializerMethodField()
    reversal_of_id = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = Transaction
        fields = ["id", "transaction_type", "amount", "amount_minor", "status", "workflow_state",
                  "description", "reversal_of_id", "created_at"]
        read_only_fields = fields

    @extend_schema_field(OpenApiTypes.STR)
    def get_workflow_state(self, tx):
        workflow = getattr(tx, "workflow", None)
        return workflow.state if workflow else None


class AdminTransactionSerializer(TransactionSerializer):
    """Admin list: also says which wallets the money left and entered."""

    from_wallet_id = serializers.SerializerMethodField()
    to_wallet_id = serializers.SerializerMethodField()

    class Meta(TransactionSerializer.Meta):
        fields = TransactionSerializer.Meta.fields + [
            "from_wallet_id", "to_wallet_id"]
        read_only_fields = fields

    @extend_schema_field(OpenApiTypes.INT)
    def get_from_wallet_id(self, tx):
        return next((e.wallet_id for e in tx.ledger_entries.all() if e.amount_minor < 0), None)

    @extend_schema_field(OpenApiTypes.INT)
    def get_to_wallet_id(self, tx):
        return next((e.wallet_id for e in tx.ledger_entries.all() if e.amount_minor > 0), None)


class PostingResultSerializer(serializers.Serializer):
    transaction = TransactionSerializer()
    replayed = serializers.BooleanField(
        help_text="True when this was a retry of an earlier request: nothing new was posted")
    balance = MoneyField(source="balance_minor", allow_null=True,
                         help_text="Your wallet balance afterwards (EGP)")
    balance_minor = serializers.IntegerField(
        allow_null=True, help_text="Same in piastres")
    fee = MoneyField(source="fee_minor",
                     help_text="Transfer fee charged to the sender (EGP)")
    fee_minor = serializers.IntegerField()


def mask_counterparty(name):
    """"Ahmed Mohamed Ali" -> "Ahmed M******"."""
    parts = name.split()
    if len(parts) < 2:
        return "".join(parts)
    return f"{parts[0]} {parts[1][0]}{'*' * (len(parts[1]) - 1)}"


def _value(row, field):
    return row[field] if isinstance(row, dict) else getattr(row, field)


class CounterpartyListSerializer(serializers.ListSerializer):
    """Adds the other person's masked name to transfers, using one query."""

    def to_representation(self, data):
        rows = list(data)
        entries = LedgerEntry.objects.filter(
            transaction_id__in=[_value(row, "transaction_id") for row in rows]
        ).select_related("wallet__user")
        # A transfer has two wallet entries: one negative and one positive.
        names = {(e.transaction_id, e.amount_minor > 0)
                  : e.wallet.user.name for e in entries}

        result = super().to_representation(rows)
        for row, item in zip(rows, result):
            other = names.get(
                (_value(row, "transaction_id"), not _value(row, "amount_minor") > 0))
            item["counterparty_name"] = mask_counterparty(
                other) if other else None
        return result


class LedgerEntrySerializer(serializers.ModelSerializer):
    wallet_id = serializers.IntegerField(read_only=True)
    transaction_id = serializers.IntegerField(read_only=True)
    transaction_type = serializers.CharField(
        source="transaction.transaction_type", read_only=True)
    description = serializers.CharField(
        source="transaction.description", read_only=True)
    amount = MoneyField(source="amount_minor",
                        help_text="Signed: positive = money in, negative = money out (EGP)")

    class Meta:
        model = LedgerEntry
        fields = ["id", "wallet_id", "transaction_id", "transaction_type", "description",
                  "amount", "amount_minor", "created_at"]
        read_only_fields = fields
        list_serializer_class = CounterpartyListSerializer


# statements
class StatementQuerySerializer(serializers.Serializer):
    start_date = serializers.DateField(
        required=False, help_text="YYYY-MM-DD (Cairo time), inclusive")
    end_date = serializers.DateField(
        required=False, help_text="YYYY-MM-DD (Cairo time), inclusive")


class StatementEntrySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    transaction_id = serializers.IntegerField()
    transaction_type = serializers.CharField()
    effective_transaction_type = serializers.CharField(
        help_text="For a reversal: the type of the transaction it reverses")
    description = serializers.CharField(allow_blank=True)
    amount = MoneyField(source="amount_minor")
    amount_minor = serializers.IntegerField()
    balance_after = MoneyField(source="balance_after_minor")
    balance_after_minor = serializers.IntegerField()
    transaction_amount_minor = serializers.IntegerField()
    reversal_of_transaction_id = serializers.IntegerField(allow_null=True)
    created_at = serializers.DateTimeField()

    class Meta:
        list_serializer_class = CounterpartyListSerializer


class StatementTotalsSerializer(serializers.Serializer):
    deposits_minor = serializers.IntegerField()
    withdrawals_minor = serializers.IntegerField()
    incoming_transfers_minor = serializers.IntegerField()
    outgoing_transfers_minor = serializers.IntegerField()
    fees_paid_minor = serializers.IntegerField()


class StatementSerializer(serializers.Serializer):
    wallet_id = serializers.IntegerField()
    currency = serializers.CharField()
    opening_balance = MoneyField(source="opening_balance_minor")
    opening_balance_minor = serializers.IntegerField()
    closing_balance = MoneyField(source="closing_balance_minor")
    closing_balance_minor = serializers.IntegerField()
    totals = StatementTotalsSerializer()
    entries = StatementEntrySerializer(many=True)


# intents
class IntentCreateSerializer(AmountSerializer):
    wallet_id = serializers.IntegerField(min_value=1, help_text="Your wallet")
    operation = serializers.ChoiceField(choices=IntentOperation.choices)
    counterparty_wallet_id = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, help_text="Required for transfers")


class IntentSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)
    wallet_id = serializers.IntegerField(read_only=True)
    counterparty_wallet_id = serializers.IntegerField(
        read_only=True, allow_null=True)
    amount = MoneyField(source="amount_minor")
    counterparty_name = serializers.SerializerMethodField()

    class Meta:
        model = TransactionIntent
        fields = ["id", "idempotency_key", "user_id", "wallet_id", "counterparty_wallet_id",
                  "operation", "amount", "amount_minor", "state", "created_at", "updated_at",
                  "counterparty_name"]
        read_only_fields = fields

    @extend_schema_field(OpenApiTypes.STR)
    def get_counterparty_name(self, intent):
        wallet = intent.counterparty_wallet
        return mask_name(wallet.user.name) if wallet else None


class IntentTransitionSerializer(serializers.Serializer):
    state = serializers.ChoiceField(
        choices=IntentState.choices, help_text="The new state")
    reason = serializers.CharField(
        required=False, allow_blank=True, max_length=500)


class TransferQuoteProblemSerializer(serializers.Serializer):
    code = serializers.CharField(
        help_text="For example INSUFFICIENT_FUNDS, DAILY_LIMIT_EXCEEDED")
    message = serializers.CharField()


class TransferQuoteSerializer(serializers.Serializer):
    amount = MoneyField(source="amount_minor")
    amount_minor = serializers.IntegerField()
    fee = MoneyField(source="fee_minor",
                     help_text="Fee charged to the sender (EGP)")
    fee_minor = serializers.IntegerField()
    total = MoneyField(source="total_minor",
                       help_text="amount + fee: what the sender pays (EGP)")
    total_minor = serializers.IntegerField()
    balance = MoneyField(source="balance_minor",
                         help_text="The sender's balance right now (EGP)")
    balance_minor = serializers.IntegerField()
    balance_after = MoneyField(source="balance_after_minor", allow_null=True,
                               help_text="Balance after the transfer; null when it would not be allowed")
    balance_after_minor = serializers.IntegerField(allow_null=True)
    can_transfer = serializers.BooleanField(
        help_text="False when a limit or the balance would stop it")
    problem = TransferQuoteProblemSerializer(
        allow_null=True, help_text="Why it is not allowed, or null")
