from django.urls import path

from . import views

urlpatterns = [
    path("notifications/", views.NotificationListView.as_view(),
         name="notification-list"),
    path("notifications/<int:notification_id>/read/",
         views.NotificationReadView.as_view(), name="notification-read"),
]
