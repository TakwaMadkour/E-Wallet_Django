from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    transaction_id = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = Notification
        fields = ["id", "notification_type", "title", "message",
                  "transaction_id", "is_read", "created_at"]
        read_only_fields = fields
