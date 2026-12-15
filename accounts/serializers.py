from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from core.api import MoneyField
from .models import User, UserStatus


class UserSerializer(serializers.ModelSerializer):
    wallet_id = serializers.SerializerMethodField(
        help_text="Null for admins (they have no wallet)")

    class Meta:
        model = User
        fields = ["id", "name", "email", "phone",
                  "role", "status", "wallet_id", "created_at"]
        read_only_fields = fields

    @extend_schema_field(OpenApiTypes.INT)
    def get_wallet_id(self, user):
        wallet = getattr(user, "wallet", None)
        return wallet.pk if wallet else None


class RegisterSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    phone = serializers.CharField(
        max_length=20, help_text="Egyptian number, e.g. 01012345678 or +201012345678")
    password = serializers.CharField(
        write_only=True, max_length=128, trim_whitespace=False, style={"input_type": "password"},
        help_text="At least 12 characters")


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(
        max_length=254, help_text="Email address or phone number")
    password = serializers.CharField(
        write_only=True, max_length=128, trim_whitespace=False, style={"input_type": "password"})


class LoginResponseSerializer(serializers.Serializer):
    access = serializers.CharField(
        help_text="Short-lived token: send as 'Authorization: Bearer <access>'")
    refresh = serializers.CharField(
        help_text="Long-lived token used only to get a new access token")
    user = UserSerializer()


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class ProfileUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    phone = serializers.CharField(max_length=20)
    current_password = serializers.CharField(
        write_only=True, max_length=128, trim_whitespace=False, style={"input_type": "password"})


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(
        write_only=True, max_length=128, trim_whitespace=False, style={"input_type": "password"})
    new_password = serializers.CharField(
        write_only=True, max_length=128, trim_whitespace=False, style={"input_type": "password"},
        help_text="At least 12 characters")


class CustomerStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=UserStatus.choices)
    reason = serializers.CharField(
        required=False, allow_blank=True, max_length=500)


class CustomerListSerializer(UserSerializer):
    """The admin's customers table: the usual user fields plus the wallet balance."""

    balance = MoneyField(source="balance_minor",
                         help_text="Wallet balance in EGP (calculated from the ledger)")
    balance_minor = serializers.IntegerField(
        read_only=True, help_text="Same in piastres")

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["balance", "balance_minor"]
        read_only_fields = fields
