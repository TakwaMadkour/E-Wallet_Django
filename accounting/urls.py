from django.urls import path

from . import views

urlpatterns = [
    path("accounting/trial-balance/",
         views.TrialBalanceView.as_view(), name="trial-balance"),
    path("accounting/reconciliations/",
         views.ReconciliationListCreateView.as_view(), name="reconciliations"),
]
