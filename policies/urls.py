from django.urls import path

from . import views

urlpatterns = [
    path("policies/", views.PolicyListView.as_view(), name="policy-list"),
    path("policies/<str:key>/",
         views.PolicyDetailView.as_view(), name="policy-detail"),
]
