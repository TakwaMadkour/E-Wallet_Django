from rest_framework import serializers

from core.money import MAX_MINOR

from .models import CustomPolicy, TransactionPolicy


class PolicySerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    value = serializers.IntegerField(
        help_text="Piastres for limits and fixed fees; basis points for the fee percentage")


class PolicyUpdateSerializer(serializers.Serializer):
    value = serializers.IntegerField(min_value=0)
    reason = serializers.CharField(
        required=False, allow_blank=True, max_length=500)


class PolicyValueSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransactionPolicy
        fields = ["key", "value", "updated_at"]
        read_only_fields = fields


class CustomPolicySerializer(serializers.ModelSerializer):
    value = serializers.IntegerField(min_value=1, max_value=MAX_MINOR)
    reason = serializers.CharField(write_only=True, max_length=500)

    class Meta:
        model = CustomPolicy
        fields = ["id", "name", "operation", "rule", "value",
                  "is_active", "created_at", "reason"]
        read_only_fields = ["id", "created_at"]


class CustomPolicyUpdateSerializer(serializers.Serializer):
    value = serializers.IntegerField(
        required=False, min_value=1, max_value=MAX_MINOR)
    is_active = serializers.BooleanField(required=False)
    reason = serializers.CharField(max_length=500)
