from rest_framework import serializers

from .models import TransactionPolicy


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
