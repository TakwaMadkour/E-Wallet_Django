from rest_framework import serializers

from .models import ReconciliationRun


class TrialBalanceAccountSerializer(serializers.Serializer):
    account_code = serializers.CharField()
    debit_minor = serializers.IntegerField()
    credit_minor = serializers.IntegerField()


class TrialBalanceSerializer(serializers.Serializer):
    accounts = TrialBalanceAccountSerializer(many=True)
    total_debits = serializers.IntegerField()
    total_credits = serializers.IntegerField()


class ReconciliationRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReconciliationRun
        fields = ["id", "status", "discrepancies", "created_at"]
        read_only_fields = fields
