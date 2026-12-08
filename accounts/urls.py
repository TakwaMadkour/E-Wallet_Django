from django.urls import path

from . import views

urlpatterns = [
    path("auth/register/", views.RegisterView.as_view(), name="auth-register"),
    path("auth/login/", views.LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", views.RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("users/me/", views.MeView.as_view(), name="me"),
    path("users/me/change-password/",
         views.ChangePasswordView.as_view(), name="me-change-password"),
    path("customers/", views.CustomerListView.as_view(), name="customer-list"),
    path("customers/<int:user_id>/status/",
         views.CustomerStatusView.as_view(), name="customer-status"),
]
