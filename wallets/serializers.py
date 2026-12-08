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
