from django.urls import path

from . import views

urlpatterns = [
    path("policies/", views.PolicyListView.as_view(), name="policy-list"),
    path("policies/custom/", views.CustomPolicyListView.as_view(),
         name="custom-policy-list"),
    path("policies/custom/<int:policy_id>/", views.CustomPolicyDetailView.as_view(),
         name="custom-policy-detail"),
    path("policies/<str:key>/",
         views.PolicyDetailView.as_view(), name="policy-detail"),
]
