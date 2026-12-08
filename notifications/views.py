# from django.shortcuts import render

from drf_spectacular.utils import extend_schema
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import errors

from . import services
from .models import Notification
from .serializers import NotificationSerializer


class NotificationListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer

    @extend_schema(tags=["Notifications"], summary="My notifications, newest first",
                   responses={200: NotificationSerializer(many=True), **errors(401)})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        return services.list_for_user(actor=self.request.user)


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Notifications"], summary="Mark a notification as read", request=None,
                   responses={200: NotificationSerializer, **errors(401, 404)})
    def post(self, request, notification_id):
        notification = services.mark_read(
            actor=request.user, notification_id=notification_id)
        return Response(NotificationSerializer(notification).data)
