from django.urls import path

from . import views

urlpatterns = [
    # customer money operations (wallet_id = the customer's own wallet)
    path("wallets/<int:wallet_id>/deposit/",
         views.DepositView.as_view(), name="wallet-deposit"),
    path("wallets/<int:wallet_id>/withdraw/",
         views.WithdrawView.as_view(), name="wallet-withdraw"),
    path("wallets/<int:wallet_id>/transfer/",
         views.TransferView.as_view(), name="wallet-transfer"),
    path("wallets/<int:wallet_id>/transfer/quote/",
         views.TransferQuoteView.as_view(), name="wallet-transfer-quote"),
    path("wallets/<int:wallet_id>/statement/",
         views.StatementView.as_view(), name="wallet-statement"),
    path("wallets/<int:wallet_id>/statement/csv/",
         views.StatementCsvView.as_view(), name="wallet-statement-csv"),
    # admin
    path("transactions/", views.TransactionListView.as_view(),
         name="transaction-list"),
    path("transactions/export/", views.TransactionReportView.as_view(),
         name="transaction-export"),
    path("transactions/<int:transaction_id>/reverse/",
         views.ReverseTransactionView.as_view(), name="transaction-reverse"),
    path("ledger-entries/", views.LedgerEntryListView.as_view(),
         name="ledger-entry-list"),
    # intents
    path("intents/", views.IntentListCreateView.as_view(),
         name="intent-list-create"),
    path("intents/mine/", views.MyIntentListView.as_view(), name="intent-mine"),
    path("intents/<int:intent_id>/execute/",
         views.IntentExecuteView.as_view(), name="intent-execute"),
    path("intents/<int:intent_id>/cancel/",
         views.IntentCancelView.as_view(), name="intent-cancel"),
    path("intents/<int:intent_id>/transition/",
         views.IntentTransitionView.as_view(), name="intent-transition"),
]
