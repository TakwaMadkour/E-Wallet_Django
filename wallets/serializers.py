from decimal import Decimal

from rest_framework import serializers

from core.api import MoneyField

from .models import Wallet


class WalletSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)
    balance = MoneyField(source="balance_minor",
                         help_text="Current balance in EGP")
    balance_minor = serializers.IntegerField(
        read_only=True, help_text="Current balance in piastres (100 = 1 EGP)")

    class Meta:
        model = Wallet
        fields = ["id", "user_id", "currency",
                  "balance", "balance_minor", "created_at"]
        read_only_fields = fields


class WalletCreateSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(min_value=1)


class RecipientLookupQuerySerializer(serializers.Serializer):
    phone = serializers.CharField(
        max_length=20, help_text="Egyptian number, e.g. 01012345678 or +201012345678")


class RecipientSerializer(serializers.Serializer):
    wallet_id = serializers.IntegerField(
        help_text="Use this as to_wallet_id when transferring")
    display_name = serializers.CharField(
        help_text="Masked name for the confirmation step, e.g. 'Sara S.'")


class HistoryQuerySerializer(serializers.Serializer):
    """Optional search and filters for the wallet history."""

    search = serializers.CharField(
        required=False, max_length=100,
        help_text="Part of the description, or a transaction ID")
    type = serializers.ChoiceField(
        required=False, choices=["deposit", "withdrawal", "transfer", "reversal"])
    direction = serializers.ChoiceField(
        required=False, choices=["in", "out"], help_text="Money in or out")
    start_date = serializers.DateField(
        required=False, help_text="Cairo time, inclusive")
    end_date = serializers.DateField(
        required=False, help_text="Cairo time, inclusive")
    min_amount = serializers.DecimalField(
        required=False, max_digits=14, decimal_places=2, min_value=Decimal("0"))
    max_amount = serializers.DecimalField(
        required=False, max_digits=14, decimal_places=2, min_value=Decimal("0"))

    def validate(self, data):
        for low, high in (("start_date", "end_date"), ("min_amount", "max_amount")):
            if low in data and high in data and data[low] > data[high]:
                raise serializers.ValidationError(
                    {low: f"Must not be greater than {high}."})
        return data
