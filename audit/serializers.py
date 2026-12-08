from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_id = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = AuditLog
        fields = ["id", "actor_id", "action", "entity_type", "entity_id", "old_value", "new_value",
                  "reason", "correlation_id", "created_at"]
        read_only_fields = fields
