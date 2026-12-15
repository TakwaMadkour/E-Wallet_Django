from django.urls import path

from . import views

urlpatterns = [
    path("wallets/", views.WalletCreateView.as_view(), name="wallet-create"),
    path("wallets/me/", views.MyWalletView.as_view(), name="wallet-me"),
    path("wallets/lookup/", views.RecipientLookupView.as_view(), name="wallet-lookup"),
    path("wallets/<int:wallet_id>/",
         views.WalletDetailView.as_view(), name="wallet-detail"),
    path("wallets/<int:wallet_id>/history/",
         views.WalletHistoryView.as_view(), name="wallet-history"),
]
