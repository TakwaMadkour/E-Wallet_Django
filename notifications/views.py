from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import StandardPagination, errors

from . import services
from .models import Notification
from .serializers import NotificationSerializer


class NotificationPagination(StandardPagination):
    """The usual pages, plus `unread_count`: ALL of the user's unread notifications (for the bell badge)."""

    def get_paginated_response(self, data):
        response = super().get_paginated_response(data)
        response.data["unread_count"] = services.unread_count(
            actor=self.request.user)
        return response

    def get_paginated_response_schema(self, schema):
        schema = super().get_paginated_response_schema(schema)
        schema["properties"]["unread_count"] = {
            "type": "integer", "example": 3}
        schema.setdefault("required", []).append("unread_count")
        return schema


class NotificationListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer
    pagination_class = NotificationPagination

    @extend_schema(
        tags=["Notifications"], summary="My notifications, newest first",
        description=("`unread_count` is the total number of unread notifications, even when `unread=true` "
                     "filters the list. Use it for the bell badge."),
        parameters=[OpenApiParameter(
            "unread", bool, description="true = list only the unread notifications")],
        responses={200: NotificationSerializer(many=True), **errors(401)},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        unread_only = self.request.query_params.get(
            "unread", "").lower() in ("true", "1")
        return services.list_for_user(actor=self.request.user, unread_only=unread_only)


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Notifications"], summary="Mark a notification as read", request=None,
                   responses={200: NotificationSerializer, **errors(401, 404)})
    def post(self, request, notification_id):
        notification = services.mark_read(
            actor=request.user, notification_id=notification_id)
        return Response(NotificationSerializer(notification).data)
